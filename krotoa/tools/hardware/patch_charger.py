#!/usr/bin/env python3
"""Generate the conservative Krotoa charger from the pinned upstream driver.

The source tree is read-only. This narrow fork supports this SC89890H/CW2217
pair, keeps charging off until fresh temperature is available, and limits the
initial bring-up to 5 V USB, 500 mA input, 480 mA charge and 4.208 V regulation.
"""
from pathlib import Path
import hashlib
import sys

source, destination = map(Path, sys.argv[1:])
s = source.read_text()
original = s


def replace(old, new):
    global s
    if s.count(old) != 1:
        raise RuntimeError(f"Pinned driver marker changed: {old[:100]}")
    s = s.replace(old, new)


replace('#include <linux/power_supply.h>', '#include <linux/power_supply.h>\n#include "charging_policy.h"')
replace('struct power_supply *temp_psy;\t/* measures the pack, if the TS pin does not */',
        'struct power_supply *temp_psy; /* fresh CW2217 pack sensor */\n\tstruct delayed_work temperature_work;\n\tbool temperature_allowed;')
replace('.cache_type = REGCACHE_MAPLE,', '.cache_type = REGCACHE_NONE,')
replace('''	u8 idx;

	if (id >= TBL_TREG)''', '''	u8 idx;

	/* Initial Krotoa qualification caps apply to every request path. */
	if (id == TBL_IINLIM) value = min(value, (u32)KROTOA_MAX_INPUT_UA);
	if (id == TBL_ICHG) value = min(value, (u32)KROTOA_MAX_CHARGE_UA);
	if (id == TBL_VREG) value = min(value, (u32)KROTOA_MAX_VOLTAGE_UV);
	if (id == TBL_IPRECHG) value = min(value, (u32)120000);
	if (id == TBL_ITERM) value = min(value, (u32)90000);

	if (id >= TBL_TREG)''')
# Prevent autonomous detection from raising the fixed qualification limit.
replace('return bq25890_field_write(bq, F_FORCE_DPM, 1);',
        'return bq25890_field_write(bq, F_IINLIM,\n\t\tbq25890_find_idx(bq, KROTOA_MAX_INPUT_UA, TBL_IINLIM));')
replace('ret = bq25890_field_write(bq, F_CHG_CFG, 1);',
        'ret = bq25890_field_write(bq, F_CHG_CFG, 0);')
replace('''		 * Ensure charging is enabled, on some boards where the fw
		 * takes care of initalizition F_CHG_CFG is set to 0 before
		 * handing control over to the OS.''', '''		 * Keep charging off until the fresh-temperature guard authorizes it.
		 * Do not trust the boot firmware's previous charging state.''')
replace('"Enabling charging failed %d\\n"', '"Disabling charging failed %d\\n"')
replace('''	/* disable watchdog */''', '''	/* Fixed 500 mA input; no autonomous DP/DM negotiation in this stage. */
	ret = bq25890_field_write(bq, F_AUTO_DPDM_EN, 0);
	if (ret) return ret;
	ret = bq25890_field_write(bq, F_IINLIM,
		bq25890_find_idx(bq, KROTOA_MAX_INPUT_UA, TBL_IINLIM));
	if (ret) return ret;

	/* disable watchdog */''')

guard = r'''
/* Only a fresh, error-reporting provider can authorize charging. A software
 * guard cannot switch the chip off if the I2C bus stops accepting writes. */
static int krotoa_fresh_temperature(struct bq25890_device *bq, int *value)
{
	union power_supply_propval v;
	int ret;
	if (!bq->temp_psy || READ_ONCE(bq->temp_psy->removing))
		return -ENODEV;
	ret = power_supply_get_property(bq->temp_psy, POWER_SUPPLY_PROP_MODEL_NAME, &v);
	if (ret) return ret;
	if (!v.strval || strcmp(v.strval, KROTOA_FRESH_SENSOR))
		return -EOPNOTSUPP;
	ret = power_supply_get_property(bq->temp_psy, POWER_SUPPLY_PROP_TEMP, &v);
	if (!ret) *value = v.intval;
	return ret;
}

static void krotoa_charge_off(void *data)
{
	struct bq25890_device *bq = data;
	int ret;
	mutex_lock(&bq->lock);
	ret = regmap_field_force_write(bq->rmap_fields[F_CHG_CFG], 0);
	if (!ret) bq->temperature_allowed = false;
	mutex_unlock(&bq->lock);
	if (ret) dev_err_ratelimited(bq->dev, "charging-off write failed: %d\n", ret);
}

static void krotoa_temperature_update(struct bq25890_device *bq)
{
	int temp = INT_MIN, ret, bus, pg;
	bool allow, old;
	ret = krotoa_fresh_temperature(bq, &temp);
	mutex_lock(&bq->lock);
	old = bq->temperature_allowed;
	pg = bq25890_field_read(bq, F_PG_STAT);
	allow = krotoa_temperature_allows(ret, temp, old) && pg == 1;
	/* Reassert conservative limits before any enable; never infer write success. */
	if (allow) {
		bus = regmap_field_force_write(bq->rmap_fields[F_IINLIM],
			bq25890_find_idx(bq, KROTOA_MAX_INPUT_UA, TBL_IINLIM));
		if (!bus) bus = regmap_field_force_write(bq->rmap_fields[F_ICHG],
			bq25890_find_idx(bq, KROTOA_MAX_CHARGE_UA, TBL_ICHG));
		if (!bus) bus = regmap_field_force_write(bq->rmap_fields[F_VREG],
			bq25890_find_idx(bq, KROTOA_MAX_VOLTAGE_UV, TBL_VREG));
		if (bus) { allow = false; ret = bus; }
	}
	bus = regmap_field_force_write(bq->rmap_fields[F_CHG_CFG], allow);
	if (!bus) bq->temperature_allowed = allow;
	mutex_unlock(&bq->lock);
	if (bus)
		dev_err_ratelimited(bq->dev, "charging gate write failed: %d\n", bus);
	else if (old != allow)
		dev_info(bq->dev, "fresh-temperature charging=%s temperature=%d read_status=%d\n",
			allow ? "enabled" : "disabled", temp, ret);
}

static void krotoa_temperature_work(struct work_struct *work)
{
	struct bq25890_device *bq = container_of(work, struct bq25890_device, temperature_work.work);
	krotoa_temperature_update(bq);
	schedule_delayed_work(&bq->temperature_work, HZ);
}

static void krotoa_guard_stop(void *data)
{
	struct bq25890_device *bq = data;
	cancel_delayed_work_sync(&bq->temperature_work);
	krotoa_charge_off(bq);
}

'''
replace('static int bq25890_hw_init(struct bq25890_device *bq)',
        guard + 'static int bq25890_hw_init(struct bq25890_device *bq)')
replace('''	bq->temp_psy = psy;

	return 0;''', '''	/* Supplier removal must first stop/unbind this consumer's worker. */
	if (!device_link_add(dev, psy->dev.parent, DL_FLAG_AUTOREMOVE_CONSUMER))
		return -ENOMEM;
	bq->temp_psy = psy;

	return 0;''')
replace('\tINIT_DELAYED_WORK(&bq->pump_express_work, bq25890_pump_express_work);',
        '\tINIT_DELAYED_WORK(&bq->pump_express_work, bq25890_pump_express_work);\n\tINIT_DELAYED_WORK(&bq->temperature_work, krotoa_temperature_work);')
replace('''	ret = bq25890_fw_probe(bq);''', '''	if (bq->chip_version != SC89890H)
		return -ENODEV;
	/* Turn charging off before any missing property or supplier can defer. */
	ret = regmap_field_force_write(bq->rmap_fields[F_CHG_CFG], 0);
	if (ret) return ret;
	ret = devm_add_action_or_reset(dev, krotoa_charge_off, bq);
	if (ret) return ret;

	ret = bq25890_fw_probe(bq);''')
replace('''	ret = bq25890_temp_psy_probe(bq);''', '''	if (!bq->skip_reset || bq->read_back_init_data || bq->pump_express_vbus_max ||
	    !device_property_present(dev, BQ25890_TEMP_SUPPLY))
		return dev_err_probe(dev, -EINVAL, "Krotoa requires skip-reset and a fresh pack sensor\n");
	ret = bq25890_temp_psy_probe(bq);'''.replace('sensor\n', 'sensor\\n'))
replace('''	bq25890_charger_external_power_changed(bq->charger);

	return 0;''', '''	bq25890_charger_external_power_changed(bq->charger);
	/* Last devres action: stop work before releasing power-supply references. */
	ret = devm_add_action_or_reset(dev, krotoa_guard_stop, bq);
	if (ret) return ret;
	krotoa_temperature_update(bq);
	schedule_delayed_work(&bq->temperature_work, HZ);

	return 0;''')
for name in ['bq25890_remove', 'bq25890_shutdown', 'bq25890_suspend']:
    start = s.index(name + '(')
    pos = s.index('\n\n', s.index('struct bq25890_device *bq =', start))
    s = s[:pos] + '\n\tkrotoa_guard_stop(bq);' + s[pos:]
start = s.index('static int bq25890_resume(')
pos = s.index('\n\treturn ret;', start)
s = s[:pos] + '\n\tif (!ret) schedule_delayed_work(&bq->temperature_work, 0);\n' + s[pos:]
replace('.name = "bq25890-charger",', '.name = "krotoa-charger",')
destination.write_text(s)
print('Pinned source sha256:', hashlib.sha256(original.encode()).hexdigest())
print('Guarded source sha256:', hashlib.sha256(s.encode()).hexdigest())

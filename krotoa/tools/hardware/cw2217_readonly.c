// SPDX-License-Identifier: GPL-2.0-only
/* CW2217 telemetry for Krotoa. Register definitions/units follow Cellwise's
 * driver at W-Floyd/linux c545b9e890d723b5dd0beb6a7a067a0e16088e65,
 * drivers/power/supply/cw221x_battery.c. No reset, profile or calibration writes.
 * Every property request reads the chip; an I2C error never returns cached data.
 */
#include <linux/delay.h>
#include <linux/i2c.h>
#include <linux/module.h>
#include <linux/power_supply.h>
#include "charging_policy.h"

struct cw2217_ro {
	struct i2c_client *client;
	u32 rsense_uohm;
	int charge_full_uah;
};

static int cw_read(struct cw2217_ro *cw, u8 reg, u8 *data, u8 size)
{
	int ret = i2c_smbus_read_i2c_block_data(cw->client, reg, size, data);
	if (ret < 0)
		return ret;
	return ret == size ? 0 : -EIO;
}

static int cw_word(struct cw2217_ro *cw, u8 reg, unsigned int *value)
{
	u8 a[2], b[2];
	int ret = cw_read(cw, reg, a, 2);
	if (ret)
		return ret;
	msleep(10);
	ret = cw_read(cw, reg, b, 2);
	if (ret)
		return ret;
	if (memcmp(a, b, 2)) {
		msleep(10);
		ret = cw_read(cw, reg, b, 2);
		if (ret)
			return ret;
	}
	*value = (b[0] << 8) | b[1];
	return 0;
}

static int cw_ready(struct cw2217_ro *cw)
{
	u8 id, mode, state;
	int ret = cw_read(cw, 0x00, &id, 1);
	if (ret)
		return ret;
	ret = cw_read(cw, 0x08, &mode, 1);
	if (ret)
		return ret;
	ret = cw_read(cw, 0xa7, &state, 1);
	if (ret)
		return ret;
	return id == 0xa0 && mode == 0 && (state & 0x0c) == 0x0c ? 0 : -ENODATA;
}

static enum power_supply_property cw_props[] = {
	POWER_SUPPLY_PROP_MODEL_NAME, POWER_SUPPLY_PROP_PRESENT,
	POWER_SUPPLY_PROP_VOLTAGE_NOW, POWER_SUPPLY_PROP_CURRENT_NOW,
	POWER_SUPPLY_PROP_CAPACITY, POWER_SUPPLY_PROP_TEMP,
	POWER_SUPPLY_PROP_CHARGE_FULL_DESIGN,
};

static int cw_get(struct power_supply *psy, enum power_supply_property prop,
		  union power_supply_propval *val)
{
	struct cw2217_ro *cw = power_supply_get_drvdata(psy);
	unsigned int raw;
	u8 temp;
	int ret;

	if (prop == POWER_SUPPLY_PROP_MODEL_NAME) {
		val->strval = KROTOA_FRESH_SENSOR;
		return 0;
	}
	ret = cw_ready(cw);
	if (ret)
		return ret;
	switch (prop) {
	case POWER_SUPPLY_PROP_PRESENT:
		val->intval = 1;
		return 0;
	case POWER_SUPPLY_PROP_TEMP:
		ret = cw_read(cw, 0x06, &temp, 1);
		if (ret)
			return ret;
		val->intval = cw2217_temperature(temp);
		return 0;
	case POWER_SUPPLY_PROP_VOLTAGE_NOW:
		ret = cw_word(cw, 0x02, &raw);
		if (ret)
			return ret;
		val->intval = cw2217_voltage_uv(raw);
		return val->intval >= 1500000 && val->intval <= 5000000 ? 0 : -ENODATA;
	case POWER_SUPPLY_PROP_CURRENT_NOW:
		ret = cw_word(cw, 0x0e, &raw);
		if (ret)
			return ret;
		val->intval = cw2217_current_ua((s16)raw, cw->rsense_uohm);
		return 0;
	case POWER_SUPPLY_PROP_CAPACITY:
		ret = cw_word(cw, 0x04, &raw);
		if (ret)
			return ret;
		if (raw > 100 * 256)
			return -ENODATA;
		val->intval = raw / 256;
		return 0;
	case POWER_SUPPLY_PROP_CHARGE_FULL_DESIGN:
		if (cw->charge_full_uah <= 0)
			return -ENODATA;
		val->intval = cw->charge_full_uah;
		return 0;
	default:
		return -EINVAL;
	}
}

static const struct power_supply_desc cw_desc = {
	.name = "cw2217-battery", .type = POWER_SUPPLY_TYPE_BATTERY,
	.properties = cw_props, .num_properties = ARRAY_SIZE(cw_props),
	.get_property = cw_get,
};

static int cw_probe(struct i2c_client *client)
{
	struct power_supply_config cfg = {};
	struct power_supply_battery_info *info;
	struct power_supply *psy;
	struct cw2217_ro *cw;
	u8 firmware, profile[80], expected[80];
	int ret, i;

	if (!i2c_check_functionality(client->adapter, I2C_FUNC_SMBUS_READ_I2C_BLOCK))
		return -EOPNOTSUPP;
	cw = devm_kzalloc(&client->dev, sizeof(*cw), GFP_KERNEL);
	if (!cw)
		return -ENOMEM;
	cw->client = client;
	ret = device_property_read_u32(&client->dev, "cw,user_rsense", &cw->rsense_uohm);
	if (ret || cw->rsense_uohm < 1000 || cw->rsense_uohm > 20000)
		return -EINVAL;
	ret = cw_ready(cw);
	if (ret)
		return dev_err_probe(&client->dev, ret, "gauge is not ready\n");
	ret = cw_read(cw, 0xab, &firmware, 1);
	if (ret)
		return ret;
	if ((firmware & 0xc0) != 0x40)
		return -ENODEV;
	ret = device_property_read_u8_array(&client->dev, "cellwise,battery-profile", expected, 80);
	if (ret)
		return ret;
	for (i = 0; i < 80; i += 16) {
		ret = cw_read(cw, 0x10 + i, profile + i, 16);
		if (ret)
			return ret;
	}
	if (memcmp(profile, expected, 80))
		return dev_err_probe(&client->dev, -EINVAL, "existing battery profile mismatch; no write attempted\n");
	cfg.drv_data = cw;
	cfg.fwnode = dev_fwnode(&client->dev);
	psy = devm_power_supply_register(&client->dev, &cw_desc, &cfg);
	if (IS_ERR(psy))
		return PTR_ERR(psy);
	if (!power_supply_get_battery_info(psy, &info)) {
		cw->charge_full_uah = info->charge_full_design_uah;
		power_supply_put_battery_info(psy, info);
	}
	dev_info(&client->dev, "CW2217 firmware 0x%02x: fresh read-only telemetry; existing profile matched\n", firmware);
	return 0;
}

static const struct of_device_id cw_of[] = {
	{ .compatible = "cellwise,cw2217-readonly" },
	{ .compatible = "cellwise,cw221X" }, /* runtime handover before DT update */
	{}
};
MODULE_DEVICE_TABLE(of, cw_of);
static const struct i2c_device_id cw_ids[] = { { "cw2217-ro" }, {} };
MODULE_DEVICE_TABLE(i2c, cw_ids);
static struct i2c_driver cw_driver = {
	.driver = { .name = "cw2217-readonly", .of_match_table = cw_of },
	.probe = cw_probe, .id_table = cw_ids,
};
module_i2c_driver(cw_driver);
MODULE_DESCRIPTION("CW2217 fresh read-only battery telemetry for Krotoa");
MODULE_LICENSE("GPL");

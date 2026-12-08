/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef KROTOA_CHARGING_POLICY_H
#define KROTOA_CHARGING_POLICY_H

#define KROTOA_FRESH_SENSOR "CW2217 read-only"
#define KROTOA_MAX_INPUT_UA 500000
#define KROTOA_MAX_CHARGE_UA 480000
#define KROTOA_MAX_VOLTAGE_UV 4208000

static inline int krotoa_temperature_allows(int error, int decicelsius,
					  int was_allowed)
{
	if (error || decicelsius < 150 || decicelsius > 400)
		return 0;
	return was_allowed || (decicelsius >= 170 && decicelsius <= 380);
}

static inline int cw2217_temperature(int raw)
{
	return raw * 5 - 400;
}

static inline int cw2217_current_ua(int signed_raw, unsigned int rsense_uohm)
{
	return (long long)signed_raw * 1600000 / rsense_uohm;
}

static inline int cw2217_voltage_uv(unsigned int raw)
{
	return raw * 625 / 2;
}
#endif

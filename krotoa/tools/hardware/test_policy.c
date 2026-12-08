/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include "charging_policy.h"
int main(void)
{
	const int rows[][4] = {
		{0, 149, 1, 0}, {0, 150, 1, 1}, {0, 150, 0, 0},
		{0, 169, 0, 0}, {0, 170, 0, 1}, {0, 300, 0, 1},
		{0, 380, 0, 1}, {0, 381, 0, 0}, {0, 400, 1, 1},
		{0, 401, 1, 0}, {-EIO, 300, 1, 0}, {-ENODEV, 300, 0, 0},
		{-EOPNOTSUPP, 300, 1, 0}, {0, -400, 0, 0}, {0, 875, 1, 0}
	};
	for (unsigned int i = 0; i < sizeof(rows)/sizeof(rows[0]); i++)
		assert(krotoa_temperature_allows(rows[i][0], rows[i][1], rows[i][2]) == rows[i][3]);
	assert(cw2217_temperature(140) == 300);
	assert(cw2217_temperature(0) == -400);
	assert(cw2217_current_ua(103, 5000) == 32960);
	assert(cw2217_current_ua(-103, 5000) == -32960);
	assert(cw2217_current_ua(-32768, 5000) == -10485760);
	assert(cw2217_current_ua(32767, 5000) == 10485440);
	assert(cw2217_voltage_uv(12320) == 3850000);
	puts("PASS: 15 temperature/fault boundary cases and 7 telemetry conversions");
}

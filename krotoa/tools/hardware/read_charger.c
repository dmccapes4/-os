/* Read selected SC89890H registers on Krotoa; no configuration writes.
 * I2C_RDWR writes the register address, then reads one byte. Register 0x0c
 * is deliberately excluded because reading it acknowledges latched faults. */
#define _XOPEN_SOURCE 700
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <limits.h>
#include <linux/i2c.h>
#include <linux/i2c-dev.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

/* Adapter numbers depend on probe order. Match the board node, never scan I2C. */
static int charger_bus(const char *sysfs)
{
	char expected[PATH_MAX], pattern[PATH_MAX], resolved[PATH_MAX];
	const char *node = "/firmware/devicetree/base/soc@0/geniqup@4ac0000/"
		"i2c@4a84000/charger@6a";
	if (snprintf(expected, sizeof(expected), "%s%s", sysfs, node) >= (int)sizeof(expected) ||
	    snprintf(pattern, sizeof(pattern), "%s/bus/i2c/devices/*-006a/of_node", sysfs) >= (int)sizeof(pattern)) {
		errno = ENAMETOOLONG; return -1;
	}
	glob_t paths = {0};
	int result = -1, matches = 0;
	if (glob(pattern, 0, NULL, &paths) == 0) {
		for (size_t i = 0; i < paths.gl_pathc; ++i) {
			const char *path = paths.gl_pathv[i];
			if (!realpath(path, resolved) || strcmp(resolved, expected)) continue;
			const char *device = path + strlen(sysfs) + strlen("/bus/i2c/devices/");
			unsigned bus; int consumed = 0;
			if (sscanf(device, "%u-006a/of_node%n", &bus, &consumed) != 1 ||
			    !consumed || device[consumed] || bus > INT_MAX) continue;
			result = (int)bus;
			++matches;
		}
	}
	globfree(&paths);
	if (matches != 1) { errno = matches ? EEXIST : ENODEV; return -1; }
	return result;
}

int main(void)
{
	char serial[32] = {0};
	FILE *f = fopen("/sys/firmware/devicetree/base/serial-number", "rb");
	if (!f) { perror("identity"); return 1; }
	size_t n = fread(serial, 1, sizeof(serial) - 1, f);
	fclose(f);
	if (n != 11 || strcmp(serial, "ZL8324ZNRK")) {
		fputs("Krotoa identity mismatch\n", stderr); return 1;
	}
	int bus = charger_bus("/sys");
	if (bus < 0) { perror("locating Krotoa charger by board node"); return 1; }
	char device[64];
	snprintf(device, sizeof(device), "/dev/i2c-%d", bus);
	printf("charger_adapter=%s address=0x6a\n", device);
	int fd = open(device, O_RDWR | O_CLOEXEC);
	if (fd < 0) { perror(device); return 1; }
	uint8_t regs[] = {0x00, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x0b, 0x14};
	uint8_t values[0x15] = {0};
	for (size_t i = 0; i < sizeof(regs); ++i) {
		struct i2c_msg msgs[2] = {
			{.addr = 0x6a, .len = 1, .buf = &regs[i]},
			{.addr = 0x6a, .flags = I2C_M_RD, .len = 1, .buf = &values[regs[i]]}
		};
		struct i2c_rdwr_ioctl_data transfer = {.msgs = msgs, .nmsgs = 2};
		int transferred = ioctl(fd, I2C_RDWR, &transfer);
		if (transferred != 2) {
			if (transferred < 0) perror("I2C transaction");
			else fprintf(stderr, "incomplete I2C transaction: %d of 2 messages\n", transferred);
			close(fd); return 1;
		}
		printf("%02x=%02x\n", regs[i], values[regs[i]]);
	}
	close(fd);
	printf("charging_enabled=%d input_limit_ua=%d charge_current_ua=%d regulation_uv=%d\n",
	       !!(values[3] & 0x10), 100000 + (values[0] & 0x3f) * 50000,
	       (values[4] & 0x7f) * 60000, 3840000 + (values[6] >> 2) * 16000);
	return 0;
}

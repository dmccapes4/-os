/* Read selected SC89890H registers on Krotoa; no configuration writes.
 * I2C_RDWR writes the register address, then reads one byte. Register 0x0c
 * is deliberately excluded because reading it acknowledges latched faults. */
#include <fcntl.h>
#include <linux/i2c.h>
#include <linux/i2c-dev.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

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
	int fd = open("/dev/i2c-0", O_RDWR | O_CLOEXEC);
	if (fd < 0) { perror("i2c-0"); return 1; }
	uint8_t regs[] = {0x00, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x0b, 0x14};
	uint8_t values[0x15] = {0};
	for (size_t i = 0; i < sizeof(regs); ++i) {
		struct i2c_msg msgs[2] = {
			{.addr = 0x6a, .len = 1, .buf = &regs[i]},
			{.addr = 0x6a, .flags = I2C_M_RD, .len = 1, .buf = &values[regs[i]]}
		};
		struct i2c_rdwr_ioctl_data transfer = {.msgs = msgs, .nmsgs = 2};
		if (ioctl(fd, I2C_RDWR, &transfer) != 2) {
			perror("incomplete I2C transaction"); close(fd); return 1;
		}
		printf("%02x=%02x\n", regs[i], values[regs[i]]);
	}
	close(fd);
	printf("charging_enabled=%d input_limit_ua=%d charge_current_ua=%d regulation_uv=%d\n",
	       !!(values[3] & 0x10), 100000 + (values[0] & 0x3f) * 50000,
	       (values[4] & 0x7f) * 60000, 3840000 + (values[6] >> 2) * 16000);
	return 0;
}

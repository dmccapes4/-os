/* MT6768 WMT initialization for the installed ONN 6.6 vendor driver.
 * The driver's newer ioctl 10 registers connsys platform hardware before
 * chip discovery; older openmttools omit it and receive chip ID zero.
 */
#include <fcntl.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <unistd.h>
#define GET_SOC_CHIP _IOR('w', 3, int)
#define SET_CHIP _IOW('w', 1, int)
#define MODULE_INIT _IOR('w', 4, int)
#define MODULE_CLEANUP _IOR('w', 5, int)
#define HARDWARE_INIT _IOR('w', 10, int)
int main(void) {
    int fd = open("/dev/wmtdetect", O_RDWR | O_NOCTTY);
    if (fd < 0) { perror("open wmtdetect"); return 1; }
    if (ioctl(fd, HARDWARE_INIT, 0) < 0) { perror("initialize connsys hardware"); return 1; }
    int chip = ioctl(fd, GET_SOC_CHIP, 0);
    printf("WMT hardware chip: 0x%04x\n", chip);
    if (chip != 0x6768) { fprintf(stderr, "Unexpected chip; initialization stopped\n"); return 1; }
    if (ioctl(fd, SET_CHIP, chip) < 0) { perror("set WMT chip"); return 1; }
    if (ioctl(fd, MODULE_CLEANUP, chip) < 0) { perror("clean up WMT module"); return 1; }
    if (ioctl(fd, MODULE_INIT, chip) < 0) { perror("initialize WMT module"); return 1; }
    close(fd);
    puts("WMT core initialized");
    return 0;
}

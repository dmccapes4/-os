/* Local recovery helper for an already identified Krotoa rescue session.
 * Build with the pinned ARM64 toolchain. Does not open storage or flash.
 * The caller must unmount phone storage and choose /sys/kernel/reboot/mode.
 */
#include <linux/reboot.h>
#include <stdio.h>
#include <sys/syscall.h>
#include <unistd.h>

int main(void)
{
    sync();
    syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2,
            LINUX_REBOOT_CMD_RESTART2, "bootloader");
    perror("restart into bootloader returned");
    return 1;
}

#!/bin/sh
# Run inside the existing ARM64 recovery toolchain container.
set -eu
if [ "$#" -ne 4 ]; then
    echo "Usage: $0 STATIC_BUSYBOX STATIC_DROPBEAR_MULTI PUBLIC_KEY OUTPUT_DIR" >&2
    exit 2
fi
busybox=$1
dropbear=$2
public_key=$3
out=$4
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$out/root"
root=$out/root
test ! -e "$root/init"
for bin in "$busybox" "$dropbear"; do
    aarch64-linux-gnu-readelf -h "$bin" | grep -q 'Machine:.*AArch64'
    if aarch64-linux-gnu-readelf -l "$bin" | grep -q INTERP; then
        echo "Expected a statically linked ARM64 binary: $bin" >&2
        exit 1
    fi
done
grep -q '^ssh-ed25519 ' "$public_key"
mkdir -p "$root/bin" "$root/sbin" "$root/etc" "$root/root/.ssh" \
    "$root/proc" "$root/sys" "$root/dev" "$root/run" "$root/arch"
cp "$busybox" "$root/bin/busybox"
for applet in sh mount mkdir mknod chmod insmod mdev watchdog ip basename \
    udhcpd seq findfs sleep cp switch_root dmesg cat ls chroot reboot poweroff \
    dd sync blkid find readlink uname grep head tail ps kill touch; do
    ln -s busybox "$root/bin/$applet"
done
cp "$dropbear" "$root/sbin/dropbearmulti"
ln -s dropbearmulti "$root/sbin/dropbear"
ln -s dropbearmulti "$root/sbin/dropbearkey"
cp "$source_dir/init" "$root/init"
cp "$source_dir/load-module.sh" "$root/sbin/onn-load-module"
chmod 755 "$root/sbin/onn-load-module"
chmod 755 "$root/init" "$root/bin/busybox" "$root/sbin/dropbearmulti"
aarch64-linux-gnu-gcc -static -Os -s "$source_dir/bootloader-reboot.c" \
    -o "$root/sbin/bootloader-reboot"
cp "$public_key" "$root/root/.ssh/authorized_keys"
chmod 700 "$root/root" "$root/root/.ssh"
chmod 600 "$root/root/.ssh/authorized_keys"
printf 'root::0:0:USB rescue:/root:/bin/sh\n' > "$root/etc/passwd"
printf 'root:x:0:\n' > "$root/etc/group"
printf '/bin/sh\n' > "$root/etc/shells"
printf 'start 172.16.44.2\nend 172.16.44.2\ninterface usb0\noption subnet 255.255.255.0\noption lease 3600\nlease_file /run/udhcpd.leases\npidfile /run/udhcpd.pid\n' > "$root/etc/udhcpd.conf"
(cd "$root"; find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0) \
    | lz4 -l -9 -c > "$out/ramdisk.cpio.lz4"
mkbootimg --header_version 4 --ramdisk "$out/ramdisk.cpio.lz4" \
    --os_version 16.0.0 --os_patch_level 2026-02-05 --output "$out/init_boot.img"
test "$(stat -c %s "$out/init_boot.img")" -lt 8388608
truncate -s 8388608 "$out/init_boot.img"
sha256sum "$out/init_boot.img"

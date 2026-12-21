#!/bin/sh
# Inspect by default. --erase removes Android super/userdata, keeping the GPT,
# bootloader, active Linux startup, kernel, vendor ramdisk and calibration intact.
set -eu
mode=${1:---inspect}
case "$mode" in --inspect|--erase) ;; *) echo "Usage: $0 [--inspect|--erase]" >&2; exit 2;; esac
test "$(uname -m)" = aarch64
grep -qx ID=archarm /etc/os-release
test "$(readlink /proc/1/exe)" = /usr/lib/systemd/systemd
test "$(findmnt -no UUID /)" = c6afddb7-e46b-469f-8010-e00db8aa4c8e

check_partition() {
    block=$1 name=$2 bytes=$3
    test -b "/dev/$block"
    grep -qx "PARTNAME=$name" "/sys/class/block/$block/uevent"
    test "$(blockdev --getsize64 "/dev/$block")" = "$bytes"
    if [ "$mode" = --inspect ]; then
        echo "$block: $name, $bytes bytes"
        blkid "/dev/$block" || :
        findmnt -rn -S "/dev/$block" || :
        return
    fi
    test -z "$(ls -A "/sys/class/block/$block/holders")"
    if findmnt -rn -S "/dev/$block"; then
        echo "Refusing mounted partition: $block" >&2
        exit 1
    fi
    echo "$block: $name, $bytes bytes, not mounted, no dependent mappings"
}
check_partition mmcblk0p47 super 9663676416
check_partition mmcblk0p48 userdata 51519651840
if [ "$mode" = --inspect ]; then
    echo 'No changes. --erase discards Android system/data and creates two Linux data filesystems.'
    exit 0
fi

# Refuse to reformat storage that has already been converted to Linux.
magic=$(dd if=/dev/mmcblk0p47 bs=1 skip=4096 count=4 status=none | od -An -tx1 | tr -d ' \n')
test "$magic" = 67446c61

# This marker is written only after the off-device hardware archive is verified.
grep -Eq '^ARCHIVE_SHA256=[0-9a-f]{64}$' /usr/local/share/onn-hardware/PRESERVED
test -s /usr/lib/firmware/onn7core/WIFI_RAM_CODE_soc1_0_1a_1.bin
test -s /usr/local/share/onn-hardware/vendor-dlkm/lib/modules/CPU_DVFS.ko
test -s /usr/local/share/onn-hardware/system-dlkm/lib/modules/8021q.ko
for target in /srv/storage /srv/extra; do
    if mountpoint -q "$target"; then echo "Already mounted: $target" >&2; exit 1; fi
done

# Deliberately never modifies any other partition or the partition table.
for item in 'mmcblk0p47 arch-extra /srv/extra' 'mmcblk0p48 arch-data /srv/storage'; do
    set -- $item
    block=$1 label=$2 target=$3
    echo "Discarding retired Android partition: /dev/$block"
    blkdiscard "/dev/$block"
    mkfs.ext4 -F -L "$label" -E lazy_itable_init=0 "/dev/$block"
    uuid=$(blkid -s UUID -o value "/dev/$block")
    test -n "$uuid"
    mkdir -p "$target"
    if ! grep -qF "UUID=$uuid " /etc/fstab; then
        printf 'UUID=%s %s ext4 defaults,noatime,nofail 0 2\n' "$uuid" "$target" >> /etc/fstab
    fi
    mount "$target"
    findmnt "$target"
done
sync
echo 'Android super/userdata are replaced by Linux filesystems. SD remains the root filesystem.'

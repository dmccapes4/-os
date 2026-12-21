#!/bin/sh
# Run in native rescue. Reads the selected boot partitions, stages in RAM,
# and streams one compressed hardware bundle to stdout. Never writes eMMC.
set -eu
out=/run/onn-stock-hardware
test ! -e "$out"
mkdir -p "$out"
while read -r label device; do
    grep -qx "PARTNAME=$label" "/sys/class/block/$device/uevent"
    dd if="/dev/$device" of="$out/$label.img" bs=1048576
done <<'PARTITIONS'
boot_a mmcblk0p25
vendor_boot_a mmcblk0p26
dtbo_a mmcblk0p28
init_boot_b mmcblk0p44
vbmeta_a mmcblk0p5
PARTITIONS
uname -a > "$out/kernel.txt"
printf '%s\n' \
    'Read from ONN 36020962 during native Linux rescue.' \
    'boot_a, vendor_boot_a, dtbo_a and vbmeta_a were not modified by this port.' \
    'init_boot_b is an unqualified inactive-slot image; its bootability is not asserted.' \
    'The original init_boot_a was replaced before it could be exported.' \
    > "$out/README.txt"
(cd "$out"; sha256sum ./*.img > SHA256SUMS)
tar -czf - -C "$out" .

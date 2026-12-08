#!/bin/sh
# Run ONLY in the previously verified RAM rescue, with userdata mounted at $1.
# This changes service startup, never the boot image, partition table or secrets.
set -eu
target=${1:?Usage: quarantine_wifi.sh /mnt/krotoa}
test "$target" = /mnt/krotoa
test "$(tr -d '\000' </sys/firmware/devicetree/base/serial-number)" = ZL8324ZNRK
test "$(head -n 1 /etc/krotoa-build-id)" = rescue-20261207-r2
device=$(awk -v target="$target" '$2 == target {print $1}' /proc/mounts)
test -b "$device"
name=${device##*/}
grep -qx 'PARTUUID=ca656aaf-7ddd-7711-dcdd-50735f45bdf1' "/sys/class/block/$name/uevent"
grep -qx 'PARTNAME=userdata' "/sys/class/block/$name/uevent"
test -f "$target/etc/debian_version"
test ! -e "$target/root/wifi-quarantine-20261208"
backup=$target/root/wifi-quarantine-20261208
mkdir -m 700 "$backup"
cp -a "$target/etc/systemd/system" "$backup/systemd-system"
cp -a "$target/usr/local/share/krotoa/wifi-addon-manifest.json" "$backup/"
mkdir -p "$target/etc/krotoa"
printf '%s\n' 'Wi-Fi held after operator-reported whole-home gateway disruption, 2026-12-08.' >"$target/etc/krotoa/wifi-disabled"
for unit in krotoa-radio.service wpa_supplicant@wlan0.service wpa_supplicant.service; do
    unit_path=$target/etc/systemd/system/$unit
    if test -e "$unit_path" || test -L "$unit_path"; then
        mv "$unit_path" "$backup/$unit"
    fi
    ln -s /dev/null "$unit_path"
    test "$(readlink "$unit_path")" = /dev/null
done
sync
printf '%s\n' 'QUARANTINED: radio and Wi-Fi supplicant masked. Existing credentials preserved. No boot or calibration writes.'

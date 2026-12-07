#!/bin/bash
# Flash the fixed kyrios-standalone.img to the lirvol SD card.
# Run as root after inserting the SD card into satan-sums.
# Usage: sudo bash kyrios/flash-kyrios.sh

set -e

IMG="$(dirname "$0")/_build/standalone/kyrios-standalone.img"
if [ ! -f "$IMG" ]; then
    echo "ERROR: image not found: $IMG" >&2
    exit 1
fi

# Find the FAT boot partition on the SD card (not the NVMe)
BOOT=""
for dev in /dev/mmcblk0p1 /dev/sda1 /dev/sdb1 /dev/sdc1; do
    if [ -b "$dev" ]; then
        LABEL=$(blkid -s LABEL -o value "$dev" 2>/dev/null || true)
        # Pi 5 FAT boot partition is typically labeled bootfs or has no label
        PARENT=$(echo "$dev" | sed 's/p[0-9]*$//' | sed 's/[0-9]*$//')
        SIZE=$(lsblk -dn -o SIZE "$PARENT" 2>/dev/null || true)
        echo "Candidate: $dev  label='$LABEL'  parent=$PARENT  size=$SIZE"
        BOOT="$dev"
        break
    fi
done

if [ -z "$BOOT" ]; then
    echo "ERROR: no SD card partition found. Is the card inserted?" >&2
    exit 1
fi

MNT=$(mktemp -d)
mount "$BOOT" "$MNT"

echo "Mounted $BOOT at $MNT"
echo "Existing image: $(ls -lh "$MNT"/kyrios-standalone.img 2>/dev/null || echo '(none)')"

cp "$IMG" "$MNT/kyrios-standalone.img"
sync
umount "$MNT"
rmdir "$MNT"

echo "Done. $(sha256sum "$IMG" | awk '{print $1}') written to $BOOT"
echo "Reinsert SD card into lirvol and power on."

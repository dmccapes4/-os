#!/usr/bin/env bash
# remote_mounts.sh — All attached storage: filesystems, block devs, usb drives.
set -u
uname_s=$(uname -s 2>/dev/null || echo unknown)

echo "== filesystems"
if [ "$uname_s" = Darwin ]; then
    df -h | grep -v '^map'
else
    df -hT -x tmpfs -x devtmpfs -x squashfs -x overlay 2>/dev/null
fi

echo
echo "== block devices"
if command -v lsblk >/dev/null 2>&1; then
    lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT,LABEL,UUID 2>/dev/null
elif [ "$uname_s" = Darwin ]; then
    diskutil list 2>/dev/null | head -40
fi

echo
echo "== USB storage"
if [ "$uname_s" = Darwin ]; then
    system_profiler SPUSBDataType 2>/dev/null | grep -B1 -A4 'Mass Storage' | head -30
else
    lsusb 2>/dev/null | grep -iE 'storage|disk|flash|card'
fi

echo
echo "== removable mounts"
if [ "$uname_s" = Darwin ]; then
    ls -la /Volumes/ 2>/dev/null
else
    ls -la /run/media/*/ /media/*/ /mnt/ 2>/dev/null | head -30
fi

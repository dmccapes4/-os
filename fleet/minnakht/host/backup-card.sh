#!/bin/bash
# Back up Minnakht's working root card before anything is written to it.
# Reads the card only. Run on the workstation:  sudo ./backup-card.sh
set -euo pipefail

UUID=c6afddb7-e46b-469f-8010-e00db8aa4c8e   # the root the boot shim looks for
test "$(id -u)" = 0 || { echo 'Run with sudo.' >&2; exit 1; }
owner=${SUDO_USER:?Run through sudo from your own account}
home=$(getent passwd "$owner" | cut -d: -f6)

part=$(blkid -U "$UUID") || { echo "Card with UUID $UUID is not inserted." >&2; exit 1; }
disk=/dev/$(lsblk -no PKNAME "$part")
test "$(lsblk -dno RM "$disk" | tr -d ' ')" = 1 || { echo "$disk is not removable; stopping." >&2; exit 1; }
if findmnt -rn -S "$part" >/dev/null; then
    echo "$part is mounted. Unmount it first." >&2; exit 1
fi

dest=$home/dev/device-backups/minnakht-card-$(date +%Y%m%d-%H%M%S)
install -d -m 700 -o "$owner" -g "$owner" "$home/dev/device-backups" "$dest"
echo "Card:   $part on $disk"
echo "Backup: $dest"

used=$(dumpe2fs -h "$part" 2>/dev/null | awk -F: '
    /^Block count/ {c=$2} /^Free blocks/ {f=$2} /^Block size/ {b=$2} END {printf "%.0f", (c-f)*b}')
free=$(df --output=avail -B1 "$dest" | tail -1)
echo "Used on card: $((used / 1000000)) MB. Free here: $((free / 1000000)) MB."
test "$free" -gt $((used * 2)) || { echo 'Not enough free space.' >&2; exit 1; }

sfdisk -d "$disk" > "$dest/partition-table.txt"
dumpe2fs -h "$part" > "$dest/filesystem.txt" 2>&1
# Copies used blocks only, into a sparse image.
e2image -rap "$part" "$dest/root.img"

# Check the copy, not the card. Work on the image through a read-only mount.
work=$(mktemp -d)
trap 'mountpoint -q "$work" && umount "$work"; rmdir "$work"' EXIT
mount -o loop,ro,noload "$dest/root.img" "$work"
for path in usr/lib/systemd/systemd etc/onn-bootstrap.conf etc/ssh/ssh_host_ed25519_key \
            usr/lib/firmware/onn7core/WMT_SOC.cfg usr/local/share/onn-hardware/vendor-dlkm \
            usr/local/libexec/minnakht/{busybox,radio-init,mtdaemon,stp-hci-bridge} \
            var/lib/bluetooth; do
    if [ -e "$work/$path" ]; then echo "found    $path"; else echo "MISSING  $path"; fi
done | tee "$dest/contents-check.txt"
if ! grep -q MISSING "$dest/contents-check.txt"; then
    # The pieces the new image needs, as an ordinary archive.
    tar -C "$work" --zstd -cf "$dest/hardware-files.tar.zst" \
        usr/lib/firmware/onn7core usr/local/share/onn-hardware usr/local/libexec/minnakht \
        usr/lib/modules
fi
umount "$work"

(cd "$dest" && find . -name root.img -o -name '*.tar.zst' | sort | xargs sha256sum > SHA256SUMS)
chown -R "$owner:$owner" "$dest"
chmod -R go= "$dest"
echo
if grep -q MISSING "$dest/contents-check.txt"; then
    echo 'Backup written, but some expected files are MISSING (listed above).'
    exit 1
fi
echo 'Backup complete. It holds private keys and Bluetooth bonds: keep it out of git.'

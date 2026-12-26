#!/bin/bash
# ERASE the 8 GB development card and write the Minnakht image to it.
# Run on the workstation:  sudo ./write-card.sh
# The tablet's SSH host key, authorized keys and Bluetooth bonds come from the
# card backup, so the tablet keeps its identity and stays paired.
set -euo pipefail
cd "$(dirname "$0")"

UUID=c6afddb7-e46b-469f-8010-e00db8aa4c8e   # the root the boot shim looks for
test "$(id -u)" = 0 || { echo 'Run with sudo.' >&2; exit 1; }
home=$(getent passwd "${SUDO_USER:-root}" | cut -d: -f6)
images=${IMAGES:-../image/_build}
backup=${BACKUP:-$(ls -d "$home"/dev/device-backups/minnakht-card-*/root.img | tail -1)}
for file in "$images/root.img" "$images/minnakht.tar" "$backup"; do
    test -s "$file" || { echo "Missing $file" >&2; exit 1; }
done

# Only a removable disk of 7 to 9 GB qualifies, and there must be exactly one.
mapfile -t disks < <(lsblk -dnbpo NAME,RM,SIZE,TYPE | awk '$2==1 && $4=="disk" && $3>7e9 && $3<9e9 {print $1}')
test "${#disks[@]}" = 1 || { echo "Need exactly one 8 GB card inserted; found ${#disks[@]}." >&2; exit 1; }
disk=${disks[0]}
if lsblk -nro MOUNTPOINTS "$disk" | grep -q .; then
    echo "$disk is in use. Unmount it first." >&2; exit 1
fi
for other in $(blkid -t "UUID=$UUID" -o device || :); do
    case $other in
        "$disk"*) ;;
        *) echo "Take the 128 GB card out first ($other has the same root UUID)." >&2; exit 1 ;;
    esac
done

lsblk -o NAME,SIZE,MODEL,LABEL,FSTYPE "$disk"
echo "Everything on $disk will be erased."
read -rp "Type ERASE to continue: " answer
test "$answer" = ERASE || { echo 'Nothing written.'; exit 1; }

wipefs -qa "$disk"
printf 'label: dos\nstart=2048, type=83\n' | sfdisk -q "$disk"
udevadm settle
part=$(lsblk -lnpo NAME,TYPE "$disk" | awk '$2=="part" {print $1}')
test -b "$part"
echo 'Writing...'
e2image -rap "$images/root.img" "$part"
e2fsck -fp "$part"
resize2fs "$part"
sync

work=$(mktemp -d)
mkdir "$work/card" "$work/old"
cleanup() {
    for m in card old; do if mountpoint -q "$work/$m"; then umount "$work/$m"; fi; done
    rmdir "$work/card" "$work/old" "$work"
}
trap cleanup EXIT
blockdev --flushbufs "$disk"
echo 3 > /proc/sys/vm/drop_caches
mount -o noatime "$part" "$work/card"
echo 'Reading the card back and comparing every file...'
tar --compare --numeric-owner -f "$images/minnakht.tar" -C "$work/card"

mount -o loop,ro,noload "$backup" "$work/old"
install -m 600 "$work/old/etc/ssh/ssh_host_ed25519_key" "$work/card/etc/ssh/"
install -m 644 "$work/old/etc/ssh/ssh_host_ed25519_key.pub" "$work/card/etc/ssh/"
install -d -m 700 "$work/card/root/.ssh"
# Keys from the old card plus host/authorized_keys, without repeats.
awk 'NF && !seen[$2]++' "$work/old/root/.ssh/authorized_keys" authorized_keys > "$work/card/root/.ssh/authorized_keys"
chmod 600 "$work/card/root/.ssh/authorized_keys"
rm -rf "$work/card/var/lib/bluetooth"
cp -a "$work/old/var/lib/bluetooth" "$work/card/var/lib/"
sync
cleanup
trap - EXIT
e2fsck -fn "$part"
echo
echo 'Card written and checked. It can come out of the reader now.'

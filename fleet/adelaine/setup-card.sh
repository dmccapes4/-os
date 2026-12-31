#!/bin/bash
# Put Bluetooth, blessh and Wi-Fi on Adelaine's DietPi card, so Minnakht can board it
# and it joins the home network by itself. Safe to run again on a card it already set up.
# Run on the workstation with the card in the reader:
#     sudo ./setup-card.sh
# Copies this computer's saved password for the home network, as a derived key.
set -euo pipefail
cd "$(dirname "$0")"

UUID=df97c496-0bd0-4e72-87a5-cd607fe7b76c
BOOT_UUID=1A86-151B
SSID=Breakdown
test "$(id -u)" = 0 || { echo 'Run with sudo.' >&2; exit 1; }
root=$(blkid -U "$UUID") || { echo "Adelaine's card is not inserted." >&2; exit 1; }
boot=$(blkid -U "$BOOT_UUID") || { echo 'The boot partition is missing.' >&2; exit 1; }
disk=/dev/$(lsblk -no PKNAME "$root")
test "$disk" = "/dev/$(lsblk -no PKNAME "$boot")" || { echo 'The two partitions are on different disks; stopping.' >&2; exit 1; }
test "$(lsblk -dno RM "$disk" | tr -d ' ')" = 1 || { echo "$disk is not removable; stopping." >&2; exit 1; }
if lsblk -nro MOUNTPOINTS "$disk" | grep -q .; then
    echo "$disk is mounted. Unmount it first." >&2; exit 1
fi
(cd _build/payload && sha256sum --quiet -c SHA256SUMS)

# The passphrase stays out of argument lists and is never stored on the card.
password=$(nmcli -e no -s -g 802-11-wireless-security.psk connection show "$SSID")
wifi=$(printf '%s' "$password" | python3 card-wifi.py "$SSID")
unset password

e2fsck -p "$root" || test $? = 1    # 1 means it repaired something
work=$(mktemp -d)
cleanup() {
    if mountpoint -q "$work"; then umount -R "$work"; fi
    rmdir "$work"
}
trap cleanup EXIT
mount -o noatime "$root" "$work"
test "$(cat "$work/etc/hostname")" = adelaine || { echo 'This card is not named adelaine; nothing changed.' >&2; exit 1; }
mount "$boot" "$work/boot/firmware"

# The extra mounts exist only inside this step and disappear with it.
unshare --mount --pid --fork bash -euc '
    mount -t proc proc "$1/proc"
    mount --rbind /dev "$1/dev"
    mount -t tmpfs tmpfs "$1/run"
    mkdir "$1/run/setup"
    cp _build/payload/* card-inside.sh ../blessh/fleet-wifi "$1/run/setup/"
    chroot "$1" /bin/bash /run/setup/card-inside.sh' setup "$work"

(umask 077; printf '%s\n' "$wifi" > "$work/etc/wpa_supplicant/wpa_supplicant.conf")
chmod 600 "$work/etc/wpa_supplicant/wpa_supplicant.conf"

echo
echo "Host key: $(ssh-keygen -lf "$work/etc/ssh/ssh_host_ed25519_key.pub")"
sync
cleanup
trap - EXIT
e2fsck -fn "$root"
echo
echo "Adelaine's card is ready. Put it back in Adelaine and power it on."

#!/bin/bash
# Read-only USB inventory or local backup. Never install, reboot or reconfigure a phone.
set -euo pipefail
cd "$(dirname "$0")/../.."
serial=ZL8324ZNRK
iface=enx024b52430002
udevadm info -q property -p "/sys/class/net/$iface" | grep -Fx "ID_SERIAL_SHORT=$serial"
ip route get 172.16.43.1 | grep -F "dev $iface src 172.16.43.2"
user="${KROTOA_SSH_USER:-krotoa}"
[[ "$user" == krotoa || "$user" == root ]] || { echo "Use krotoa or root" >&2; exit 2; }
phone=(ssh -T -F /dev/null -i "${KROTOA_SSH_KEY:-$HOME/.ssh/id_ed25519}" -o IdentitiesOnly=yes \
    -o ClearAllForwardings=yes -o ForwardAgent=no -o UpdateHostKeys=no \
    -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile="$PWD/config/krotoa-known-hosts-20261212" \
    "$user@172.16.43.1")
guard='set -eu
test "$(tr -d "\000" </sys/firmware/devicetree/base/serial-number)" = ZL8324ZNRK'
"${phone[@]}" "$guard"'
hostname
uname -r
id -un
findmnt -no SOURCE,FSTYPE /
df -h /
for f in /sys/class/power_supply/*/capacity /sys/class/power_supply/*/status; do
    if [ -r "$f" ]; then printf "%s " "$f"; cat "$f"; fi
done
for unit in krotoa-terminal krotoa-radio ModemManager; do
    printf "%s " "$unit"
    systemctl is-active "$unit" || true
done
ls -ld /boot/vmlinuz.gz /boot/dtbs/*fogona* /etc/krotoa/modules.json /var/lib/krotoa/modem-storage
ls -lh /var/lib/krotoa/models || true
mmcli -L || true'

[[ "${1:-}" == backup ]] || exit 0
guard+='
test "$(findmnt -n -o PARTUUID /)" = ca656aaf-7ddd-7711-dcdd-50735f45bdf1
boot=/dev/disk/by-partuuid/4e175751-08ef-3b45-e032-b418170390e3
test -b "$boot"
asroot() {
    if [ "$(id -u)" = 0 ]; then "$@"; else sudo -n -- "$@"; fi
}'
boot_hash=$("${phone[@]}" "$guard"'
asroot sha256sum "$boot"')
[[ "$boot_hash" =~ ^[a-f0-9]{64}[[:space:]] ]] || exit 1
umask 077
mkdir -p "$HOME/dev/device-backups"
dest=$(mktemp -d "$HOME/dev/device-backups/krotoa-$(date +%Y%m%d-%H%M%S)-XXXXXX")
echo "Backing up to $dest"
cd "$dest"
"${phone[@]}" "$guard"'
asroot cat "$boot"' > boot_b.img.partial
echo "${boot_hash%% *}  boot_b.img.partial" | sha256sum -c -
mv boot_b.img.partial boot_b.img
# A live backup is useful for staging. It cannot prove consistency of running services.
"${phone[@]}" "$guard"'
asroot tar --numeric-owner --one-file-system --acls --xattrs --sparse -C / -cf - .' \
    | zstd -T2 -3 -q > rootfs.tar.zst.partial
zstd -tq rootfs.tar.zst.partial
tar --zstd -tf rootfs.tar.zst.partial > members.txt
for file in boot/vmlinuz.gz boot/dtbs/sm6225-motorola-fogona-krotoa.dtb \
            etc/krotoa/modules.json usr/local/sbin/krotoa-radio \
            var/lib/krotoa/modem-storage/modem_fsg; do
    grep -Fxq "./$file" members.txt || { echo "Missing $file" >&2; exit 1; }
done
mv rootfs.tar.zst.partial rootfs.tar.zst
sha256sum boot_b.img rootfs.tar.zst > SHA256SUMS
sha256sum -c SHA256SUMS

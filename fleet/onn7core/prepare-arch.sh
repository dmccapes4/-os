#!/bin/sh
# Run from the tablet's native rescue shell after checking its SD mount.
# This prepares standard Arch services; it does not select Arch boot yet.
set -eu
root=${1:-/arch}
test "$root" != /
awk -v target="$root" '$2 == target && $3 == "ext4" {found=1} END {exit !found}' /proc/mounts
grep -q '^ID=archarm$' "$root/etc/os-release"
for file in /usr/lib/systemd/systemd /usr/bin/ssh-keygen /usr/bin/sshd; do
    test -x "$root$file"
done
if ! mountpoint -q "$root/dev"; then
    mount --bind /dev "$root/dev"
    trap 'umount "$root/dev"' EXIT
fi

mkdir -p "$root/root/.ssh" "$root/etc/ssh/sshd_config.d" \
    "$root/etc/systemd/network" "$root/etc/systemd/system/multi-user.target.wants" \
    "$root/etc/systemd/system/timers.target.wants" "$root/etc/systemd/system.conf.d" \
    "$root/usr/local/lib/onn-bootstrap" "$root/run/sshd"
touch "$root/root/.ssh/authorized_keys"
while IFS= read -r key; do
    grep -qFx "$key" "$root/root/.ssh/authorized_keys" || \
        printf '%s\n' "$key" >> "$root/root/.ssh/authorized_keys"
done < /root/.ssh/authorized_keys
chmod 700 "$root/root" "$root/root/.ssh"
chmod 600 "$root/root/.ssh/authorized_keys"
cat > "$root/etc/ssh/sshd_config.d/00-onn-maintenance.conf" <<'CONFIG'
PermitRootLogin prohibit-password
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
CONFIG
chroot "$root" /usr/bin/ssh-keygen -A
chroot "$root" /usr/bin/sshd -t
chroot "$root" /usr/bin/sshd -T > /run/onn-arch-sshd-settings
grep -iq '^passwordauthentication no$' /run/onn-arch-sshd-settings
grep -iEq '^permitrootlogin (prohibit-password|without-password)$' /run/onn-arch-sshd-settings
ln -sf /usr/lib/systemd/system/sshd.service \
    "$root/etc/systemd/system/multi-user.target.wants/sshd.service"

cat > "$root/etc/systemd/network/00-onn-usb.network" <<'CONFIG'
[Match]
MACAddress=02:4f:4e:4e:00:01
[Network]
Address=172.16.44.1/24
DHCPServer=yes
LinkLocalAddressing=no
IPv6AcceptRA=no
[DHCPServer]
PoolOffset=2
PoolSize=1
EmitRouter=no
EmitDNS=no
CONFIG
ln -sf /usr/lib/systemd/system/systemd-networkd.service \
    "$root/etc/systemd/system/multi-user.target.wants/systemd-networkd.service"

for dir in /lib/modules /first_stage_ramdisk/lib/modules; do
    if [ -f "$dir/modules.load" ]; then
        release=$(uname -r)
        mkdir -p "$root/usr/lib/modules/$release"
        cp -a "$dir/." "$root/usr/lib/modules/$release/"
        if [ -x "$root/usr/bin/depmod" ]; then
            chroot "$root" /usr/bin/depmod -a "$release"
        fi
        break
    fi
done
cat > "$root/etc/systemd/system.conf.d/50-onn-watchdog.conf" <<'CONFIG'
[Manager]
RuntimeWatchdogSec=30s
CONFIG

# Temporary qualification timer; disable it after native Arch SSH is verified.
cp /sbin/bootloader-reboot "$root/usr/local/lib/onn-bootstrap/bootloader-reboot"
cat > "$root/etc/systemd/system/onn-firstboot-recovery.service" <<'UNIT'
[Unit]
Description=Restart after an unconfirmed Arch test boot
ConditionPathExists=!/run/onn-keep-running
[Service]
Type=oneshot
ExecStart=/usr/local/lib/onn-bootstrap/bootloader-reboot
UNIT
cat > "$root/etc/systemd/system/onn-firstboot-recovery.timer" <<'UNIT'
[Unit]
Description=Time limit for the first Arch boot test
[Timer]
OnBootSec=180s
AccuracySec=1s
[Install]
WantedBy=timers.target
UNIT
ln -sf ../onn-firstboot-recovery.timer \
    "$root/etc/systemd/system/timers.target.wants/onn-firstboot-recovery.timer"
sync
echo 'Arch services prepared and SSH configuration checked. Boot mode is unchanged.'
echo 'Verify the SD and SSH host key before setting BOOT_MODE=arch.'

#!/bin/sh
# Herrij only: mount the ext4 USB labeled backup (images live under images/).
set -eu
test "$(id -u)" = 0
test "$(hostname)" = herrij
UUID=5bf9648c-53d8-4142-affa-cefed4ba4a9f
MOUNT=/mnt/backup
test "$(/sbin/blkid -s UUID -o value "/dev/disk/by-uuid/$UUID")" = "$UUID"
test "$(/sbin/blkid -s LABEL -o value "/dev/disk/by-uuid/$UUID")" = backup
test -d "$MOUNT" || install -d -m 755 "$MOUNT"
LINE="UUID=$UUID $MOUNT ext4 rw,nosuid,nodev,noatime,nofail,x-systemd.automount,x-systemd.device-timeout=5s 0 2"
if ! grep -q "^UUID=$UUID " /etc/fstab; then
  install -d -m 700 /var/backups/herrij-image
  cp -p /etc/fstab "/var/backups/herrij-image/fstab-$(date -u +%Y%m%dT%H%M%SZ)"
  printf '\n%s\n' "$LINE" >> /etc/fstab
fi
grep -q "^UUID=$UUID $MOUNT ext4 rw," /etc/fstab
systemctl daemon-reload
systemctl start "mnt-$(basename "$MOUNT").automount"
stat "$MOUNT/." >/dev/null
test "$(findmnt -n -o UUID --target "$MOUNT")" = "$UUID"
install -d -m 700 -o dylan -g dylan "$MOUNT/images"
findmnt "$MOUNT"
df -h "$MOUNT"
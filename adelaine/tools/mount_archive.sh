#!/bin/sh
# Herrij only: mount the existing NTFS archive by UUID. Never formats a disk.
set -eu
test "$(id -u)" = 0
test "$(hostname)" = herrij
test "$(id -u dylan)" = 1000
test "$(id -g dylan)" = 1000
test "$(blkid -s TYPE -o value /dev/disk/by-uuid/347F83A004BDB891)" = ntfs
test "$(blkid -s LABEL -o value /dev/disk/by-uuid/347F83A004BDB891)" = AKASHAminor
test -d /mnt/AKASHAMINOR || install -d -m 755 /mnt/AKASHAMINOR
if ! grep -q '^UUID=347F83A004BDB891 ' /etc/fstab; then
    install -d -m 700 /var/backups/herrij-camera
    cp -p /etc/fstab "/var/backups/herrij-camera/fstab-$(date -u +%Y%m%dT%H%M%SZ)"
    printf '\nUUID=347F83A004BDB891 /mnt/AKASHAMINOR ntfs3 rw,nosuid,nodev,noexec,nofail,x-systemd.automount,x-systemd.device-timeout=5s,uid=1000,gid=1000,dmask=0027,fmask=0137 0 0\n' >> /etc/fstab
fi
grep -q '^UUID=347F83A004BDB891 /mnt/AKASHAMINOR ntfs3 rw,' /etc/fstab || {
    printf '%s\n' 'Archive is held read-only; resolve its filesystem error before enabling writes.' >&2
    exit 1
}
systemctl daemon-reload
if mountpoint -q /mnt/AKASHAMINOR; then
    test "$(findmnt -n -o UUID --target /mnt/AKASHAMINOR)" = 347F83A004BDB891
    umount /mnt/AKASHAMINOR
fi
systemctl start mnt-AKASHAMINOR.automount
# Trigger automount and verify the real filesystem before creating directories.
stat /mnt/AKASHAMINOR/. >/dev/null
test "$(findmnt -n -o UUID --target /mnt/AKASHAMINOR)" = 347F83A004BDB891
runuser -u dylan -- mkdir -p /mnt/AKASHAMINOR/videos/adelaine
findmnt /mnt/AKASHAMINOR
df -h /mnt/AKASHAMINOR

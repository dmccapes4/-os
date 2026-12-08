set -eu
[ "$(cat /etc/krotoa-build-id | head -1)" = krotoa-rescue-20261207 ]
grep -qx PARTUUID=ca656aaf-7ddd-7711-dcdd-50735f45bdf1 /sys/class/block/sde27/uevent
grep -q '^/dev/sde27 /mnt/installed ext4 ro,' /proc/mounts
[ "$(sha256sum /mnt/installed/boot/vmlinuz.gz.prev | cut -d ' ' -f1)" = d5493030ca05cb7e0da0cfb5f4b5e72baae64f17d3e584900193ee726c54ed0e ]
umount /mnt/installed
mount -t ext4 -o rw,noatime /dev/sde27 /mnt/installed
mkdir /mnt/installed/boot/rollback/krotoa-console-20261207
cp /mnt/installed/etc/fstab /mnt/installed/boot/rollback/krotoa-console-20261207/fstab.before
cp /mnt/installed/boot/vmlinuz.gz /mnt/installed/boot/rollback/krotoa-console-20261207/vmlinuz.gz.before
cp /mnt/installed/boot/vmlinuz.gz.prev /mnt/installed/boot/vmlinuz.gz.krotoa-new
[ "$(sha256sum /mnt/installed/boot/vmlinuz.gz.krotoa-new | cut -d ' ' -f1)" = d5493030ca05cb7e0da0cfb5f4b5e72baae64f17d3e584900193ee726c54ed0e ]
mv /mnt/installed/boot/vmlinuz.gz.krotoa-new /mnt/installed/boot/vmlinuz.gz
printf '%s
' 'PARTUUID=ca656aaf-7ddd-7711-dcdd-50735f45bdf1 / ext4 defaults,noatime 0 1' > /mnt/installed/etc/fstab.krotoa-new
chmod 644 /mnt/installed/etc/fstab.krotoa-new
mv /mnt/installed/etc/fstab.krotoa-new /mnt/installed/etc/fstab
for unit in kangaroo-safari.service kangaroo-viewer.service kangaroo-audio.service; do
    for directory in /mnt/installed/etc/systemd/system/*.wants; do
        if [ -L "$directory/$unit" ]; then
            printf '%s -> %s
' "$directory/$unit" "$(readlink "$directory/$unit")" >> /mnt/installed/boot/rollback/krotoa-console-20261207/disabled-links.txt
            rm "$directory/$unit"
        fi
    done
    mkdir -p "/mnt/installed/etc/systemd/system/$unit.d"
    printf '[Unit]
ConditionPathExists=/etc/krotoa-enable-legacy-safari
' > "/mnt/installed/etc/systemd/system/$unit.d/krotoa-console-only.conf"
done
sync
cat /mnt/installed/etc/fstab
sha256sum /mnt/installed/boot/vmlinuz.gz /mnt/installed/boot/dtbs/sm6225-motorola-fogona-icnl9916c.dtb
cat /mnt/installed/boot/rollback/krotoa-console-20261207/disabled-links.txt
umount /mnt/installed
mount -t ext4 -o ro,noload /dev/sde27 /mnt/installed
cat /proc/mounts

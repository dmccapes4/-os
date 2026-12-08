#!/bin/sh
# Run on the installed handset after the manifest and loader have passed checks.
set -eu
test "$(tr -d '\000' </sys/firmware/devicetree/base/serial-number)" = ZL8324ZNRK
test "$(uname -r)" = 7.3.0-rc4-kangaroo-fogona+
backup=/var/backups/krotoa/module-policy-20261208
test ! -e "$backup"
mkdir -m 700 "$backup"
for profile in boot crypto wifi; do /usr/local/sbin/krotoa-load-modules "$profile" --check; done
systemd-analyze --man=no verify krotoa-modules.service krotoa-radio.service iwd.service
cp -a /etc/modules-load.d /etc/modprobe.d /etc/udev/rules.d "$backup/"
cat /proc/sys/kernel/modprobe >"$backup/kernel-helper-before"
cat /proc/modules >"$backup/modules-before"
systemctl is-enabled systemd-modules-load >"$backup/modules-load-state" || true
mkdir -p /usr/lib/krotoa/disabled
chmod 700 /usr/lib/krotoa/disabled
dpkg-divert --local --add --rename --divert /usr/lib/krotoa/disabled/modprobe /sbin/modprobe
for name in 80-drivers.rules 80-debian-compat.rules 90-nm-thunderbolt.rules; do
    test ! -e "/etc/udev/rules.d/$name" && test ! -L "/etc/udev/rules.d/$name"
    ln -s /dev/null "/etc/udev/rules.d/$name"
done
systemctl mask systemd-modules-load.service
udevadm control --reload
# Empty helper prevents kernel request_module calls from invoking an auto-loader.
/lib/systemd/systemd-sysctl /etc/sysctl.d/60-krotoa-explicit-modules.conf
test ! -s /proc/sys/kernel/modprobe || test -z "$(cat /proc/sys/kernel/modprobe)"
test ! -e /sbin/modprobe
systemctl enable krotoa-modules.service
printf 'Explicit module policy activated; reboot verification pending.\n'

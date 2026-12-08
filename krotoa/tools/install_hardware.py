#!/usr/bin/env python3
"""Validate the power/time candidate; reuse held after an intermittent reset failure.

Run on the workstation with a package directory and --install. The pre-change
DT is preserved for RAM-rescue rollback. This does not restart the phone.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

p = argparse.ArgumentParser()
p.add_argument('package', type=Path)
p.add_argument('--install', action='store_true')
a = p.parse_args()
m = json.loads((a.package / 'manifest.json').read_text())
assert m['target_serial'] == 'ZL8324ZNRK'
assert m['kernel_release'] == '7.3.0-rc4-kangaroo-fogona+'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


for name, info in m['files'].items():
    path = a.package / name
    assert not Path(name).is_absolute() and '..' not in Path(name).parts
    assert all(ch.isalnum() or ch in '/_.-+~' for ch in name)
    assert path.stat().st_size == info['bytes'] and sha(path) == info['sha256'], name
if not a.install:
    print('Local package hashes verified; no device changes (--install required).')
    raise SystemExit(0)
raise SystemExit('Installation held: R3 recovered and passed a later restart, but the earlier reset failure remains unexplained and its bundled read-charger assumes a fixed bus number. Use the separately tested diagnostic R2 on the existing installation; qualify a new package before further deployment. See README.md.')
w = Path(__file__).resolve().parents[1]
options = ['-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8',
           '-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=3',
           '-o', 'StrictHostKeyChecking=yes', '-o',
           'UserKnownHostsFile=' + str(w / 'artifacts/installation/bookworm-known-hosts-20261208')]
target = 'root@172.16.43.1'
assert a.package.name == 'hardware-20261208-r3'
subprocess.run(['scp', *options, '-r', str(a.package), target + ':/root/'], check=True)
checks = '\n'.join(info['sha256'] + '  ' + name for name, info in m['files'].items())
script = r'''set -eu
test "$(tr -d '\000' </sys/firmware/devicetree/base/serial-number)" = ZL8324ZNRK
test "$(uname -r)" = 7.3.0-rc4-kangaroo-fogona+
rootdev=$(findmnt -nro SOURCE /)
test "$(blkid -s PARTUUID -o value "$rootdev")" = ca656aaf-7ddd-7711-dcdd-50735f45bdf1
cd /root/hardware-20261208-r3
sha256sum -c - <<'KROTOA_HASHES'
''' + checks + r'''
KROTOA_HASHES
dtb=/boot/dtbs/sm6225-motorola-fogona-krotoa.dtb
case "$(sha256sum "$dtb" | cut -d ' ' -f1)" in
8948b6519bca987b9b6a7c3e8336470984ada3f9098f91bc59afbde9e01f96e9|7df9f03116d5b92746b7afd31db17f51b216169c3d2d97434c4b8aada8e1f81c|8b315fc0e980a9708c8ab73c255b1b68020e08135ba133e716aa9f0b8ea5b557) ;;
*) printf 'Unreviewed board tree; refusing installation.\n' >&2; exit 1 ;;
esac
backup=/root/krotoa-hardware-r3-rollback-20261208
test ! -e "$backup"
mkdir -m 700 "$backup"
cp -p "$dtb" "$backup/"
cp -p /etc/modprobe.d/krotoa-bringup.conf "$backup/"
cp -p manifest.json "$backup/installed-addon-manifest.json"
modules=/lib/modules/7.3.0-rc4-kangaroo-fogona+/updates/krotoa
mkdir -p "$modules"
for name in cw2217_readonly.ko krotoa_charger.ko; do
    if test -e "$modules/$name"; then cmp "$name" "$modules/$name"; fi
done
install -m 644 cw2217_readonly.ko krotoa_charger.ko "$modules/"
dpkg -i systemd-timesyncd_252.39-1~deb12u2_arm64.deb
cp -a rootfs/. /
udevadm control --reload
udevadm trigger --subsystem-match=rtc
udevadm settle --timeout=15
systemctl daemon-reload
systemctl enable systemd-timesyncd
date -u -s @KROTOA_HOST_TIME
touch /var/lib/systemd/timesync/clock
systemctl restart systemd-timesyncd
depmod 7.3.0-rc4-kangaroo-fogona+
modinfo -F filename cw2217_readonly | grep '/updates/krotoa/'
modinfo -F filename krotoa_charger | grep '/updates/krotoa/'
install -m 644 board/sm6225-motorola-fogona-krotoa.dtb "$dtb.new"
mv "$dtb.new" "$dtb"
sync
sha256sum "$dtb" "$modules/"*.ko
printf 'Installed; rollback: %s; restart not performed.\n' "$backup"
'''
script = script.replace('KROTOA_HOST_TIME', str(int(time.time())))
subprocess.run(['ssh', *options, target, 'sh', '-s'], input=script, text=True, check=True)

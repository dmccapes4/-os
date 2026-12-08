"""Validate or install Krotoa's retained Wi-Fi addon over verified USB SSH."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

p = argparse.ArgumentParser()
p.add_argument("package", type=Path)
p.add_argument("--install", action="store_true")
a = p.parse_args()
w = Path(__file__).resolve().parents[1]
m = json.loads((a.package / "manifest.json").read_text())
assert m["serial"] == "ZL8324ZNRK" and m["carrier"] == "retus"
for name, info in m["files"].items():
    assert not Path(name).is_absolute() and ".." not in Path(name).parts
    assert all(c.isalnum() or c in "/_.-+~@" for c in name), name
    data = (a.package / name).read_bytes()
    assert len(data) == info["bytes"] and hashlib.sha256(data).hexdigest() == info["sha256"], name
if not a.install:
    print("Wi-Fi addon hashes verified; no device changes.")
    raise SystemExit(0)
raise SystemExit("Retired WPA addon installer. Krotoa now uses NetworkManager/iwd and explicit modules; see README. Historical addon validation remains available without --install.")
assert a.package.name == "wifi-20261208-r3"
opts = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=5",
        "-o", "ServerAliveCountMax=3", "-o", "StrictHostKeyChecking=yes", "-o",
        f"UserKnownHostsFile={w}/artifacts/installation/bookworm-known-hosts-20261208"]
subprocess.run(["scp", *opts, "-r", str(a.package), "root@172.16.43.1:/root/"], check=True)
checks = "\n".join(f"{v['sha256']}  {k}" for k, v in m["files"].items())
for name, digest in m["stock_files"].items():
    assert len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)
    assert all(c.isalnum() or c in "_.-" for c in name) and ".." not in name
stock_checks = "\n".join(f"{digest}  /root/krotoa-radio-test/{name}" for name, digest in m["stock_files"].items())
script = r'''set -eu
test "$(tr -d '\000' </sys/firmware/devicetree/base/serial-number)" = ZL8324ZNRK
test "$(uname -r)" = 7.3.0-rc4-kangaroo-fogona+
test "$(blkid -s PARTUUID -o value "$(findmnt -nro SOURCE /)")" = ca656aaf-7ddd-7711-dcdd-50735f45bdf1
test -f /etc/wpa_supplicant/wpa_supplicant-wlan0.conf
test "$(stat -c %a /etc/wpa_supplicant/wpa_supplicant-wlan0.conf)" = 600
cd /root/wifi-20261208-r3
sha256sum -c - <<'PACKAGE_HASHES'
''' + checks + r'''
PACKAGE_HASHES
sha256sum -c - <<'STOCK_HASHES'
''' + stock_checks + r'''
STOCK_HASHES
sh prepare_wifi_board.sh
backup=/root/krotoa-wifi-install-rollback-20261208
test ! -e "$backup"
mkdir -m 700 "$backup"
cp -a /etc/systemd/network "$backup/"
cp -a /etc/resolv.conf "$backup/"
systemctl stop wpa_supplicant@wlan0
modprobe -r ath10k_snoc
systemctl stop krotoa-wifi-trial-r5
test "$(cat /sys/class/remoteproc/remoteproc0/state)" = offline
test -z "$(cat /sys/module/firmware_class/parameters/path)"
mkdir -p /lib/firmware/krotoa /lib/firmware/ath10k/WCN3990/hw1.0 /usr/local/libexec/krotoa /usr/local/share/krotoa
test ! -e /lib/firmware/krotoa/modem.mdt
cp -p /root/krotoa-radio-test/modem.* /root/krotoa-radio-test/wlanmdsp.mbn /lib/firmware/krotoa/
install -m 644 /root/krotoa-radio-test/ath10k/WCN3990/hw1.0/board-snoc-c800000.wifi.bin firmware-5.bin /lib/firmware/ath10k/WCN3990/hw1.0/
install -m 755 rmtfs tqftpserv /usr/local/libexec/krotoa/
dpkg -i libqrtr1_1.0-2_arm64.deb
cp -a rootfs/. /
chmod 755 /usr/local/sbin/krotoa-radio
sha256sum /lib/firmware/krotoa/* /lib/firmware/ath10k/WCN3990/hw1.0/* /usr/local/libexec/krotoa/* >/usr/local/share/krotoa/wifi-files.sha256
cp -a firmware-atheros-doc /usr/local/share/krotoa/
cp manifest.json /usr/local/share/krotoa/wifi-addon-manifest.json
udevadm control --reload
systemctl daemon-reload
systemd-analyze --man=no verify krotoa-radio.service wpa_supplicant@wlan0.service
systemctl enable systemd-networkd krotoa-radio wpa_supplicant@wlan0
networkctl reload
systemctl start krotoa-radio wpa_supplicant@wlan0
systemctl reset-failed krotoa-wifi-trial-r3 krotoa-wifi-trial-r4
systemctl is-active krotoa-radio systemd-networkd systemd-resolved wpa_supplicant@wlan0
sync
'''
subprocess.run(["ssh", *opts, "root@172.16.43.1", "sh", "-s"], input=script, text=True, check=True)

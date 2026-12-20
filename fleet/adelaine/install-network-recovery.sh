#!/bin/bash
# Run with systemd-run so stopping the old watchdog cannot interrupt installation.
# The caller schedules the first transition from static IPv4 to roaming separately.
set -euo pipefail
cd "$(dirname "$0")"
test "$(id -u)" = 0
backup=$(mktemp -d /var/backups/adelaine-network-20261215.XXXXXX)
put() {
    local src=$1 dest=$2 mode=$3
    if [[ -e "$dest" ]]; then mkdir -p "$backup$(dirname "$dest")"; cp -a "$dest" "$backup$dest"; fi
    install -D -m "$mode" "$src" "$dest"
    sha256sum "$dest" >> "$backup/installed.sha256"
}
for f in /etc/wpa_supplicant/wpa_supplicant.conf /etc/network/interfaces.d/wlan0.conf; do
    mkdir -p "$backup$(dirname "$f")"; cp -a "$f" "$backup$f"
done
for unit in adelaine-wifi-boot.service krotoa-prefer-hotspot.timer dietpi-wifi-monitor.service; do
    if systemctl cat "$unit" >/dev/null 2>&1; then
        systemctl cat "$unit" > "$backup/$unit.txt"
        systemctl disable --now "$unit"
    fi
done
if [[ -f /boot/dietpi.txt ]]; then
    cp --parents -a /boot/dietpi.txt "$backup/"
    sed -i 's/^CONFIG_WIFI_MONITOR=.*/CONFIG_WIFI_MONITOR=0/' /boot/dietpi.txt
fi
for name in adelaine-net adelaine-boot adelaine-bluetooth-ready adelaine-grafo-connect adelaine-ble-agent adelaine-visit; do
    put "bin/$name" "/usr/local/sbin/$name" 755
done
for name in adelaine-bluetooth-ready.service adelaine-grafo.service adelaine-grafo.timer adelaine-ble.service adelaine-boot.service; do
    put "systemd/$name" "/etc/systemd/system/$name" 644
done
put Makefile /scripts/adelaine.mk 644
python3 - <<'PY'
from pathlib import Path
import re
p=Path('/etc/wpa_supplicant/wpa_supplicant.conf')
s=p.read_text()
extra=Path('/tmp/adelaine-krotoa-network.conf')
if extra.exists() and not re.search(r'^\s*ssid="Krotoa"\s*$',s,re.M):
    s+='\n'+extra.read_text()+'\n'
# Restore ordinary automatic selection; no per-network locks or custom rankings.
s=re.sub(r'^\s*(?:disabled|priority|id_str)\s*=.*\n','',s,flags=re.M)
if not re.search(r'^\s*ctrl_interface=',s,re.M):s='ctrl_interface=DIR=/run/wpa_supplicant GROUP=netdev\n'+s
if not re.search(r'^\s*update_config=',s,re.M):s='update_config=1\n'+s
p.write_text(s);p.chmod(0o600)
extra.unlink(missing_ok=True)
PY
# Install the roaming stanza during activation, after the old interface is stopped.
install -m 644 etc/wlan0-roaming.conf /run/adelaine-wlan0-roaming.conf
printf '%s\n' "$backup" > /run/adelaine-network-backup
systemctl daemon-reload
systemctl enable --now adelaine-bluetooth-ready.service adelaine-grafo.timer
# Clear the old RemainAfterExit state so the new retry timer can run again.
systemctl stop adelaine-grafo.service
systemctl restart adelaine-grafo.timer
systemctl restart adelaine-ble.service
systemctl restart adelaine-boot.service
if ! wpa_cli -i wlan0 ping | grep -qx PONG; then
    ifup --force wlan0
fi
printf 'Radio fixes installed; backup: %s\n' "$backup"

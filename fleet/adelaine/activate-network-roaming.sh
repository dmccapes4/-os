#!/bin/bash
# One-time migration after install-network-recovery.sh, run as root.
# A separate systemd unit owns the transition even if SSH drops.
set -euo pipefail
test "$(id -u)" = 0
test -s /run/adelaine-network-backup
test -s /run/adelaine-wlan0-roaming.conf
if grep -q '^[[:space:]]*wpa-roam ' /etc/network/interfaces.d/wlan0.conf; then
    echo 'Already configured for DHCP roaming.'
    exit 0
fi
cat > /run/adelaine-rollback-roaming.sh <<'EOF'
#!/bin/bash
set -eu
backup=$(cat /run/adelaine-network-backup)
ifdown --force wlan0 || true
cp -a "$backup/etc/network/interfaces.d/wlan0.conf" /etc/network/interfaces.d/wlan0.conf
cp -a "$backup/etc/wpa_supplicant/wpa_supplicant.conf" /etc/wpa_supplicant/wpa_supplicant.conf
ip -4 addr flush dev wlan0
ifup wlan0
EOF
cat > /run/adelaine-activate-roaming.sh <<'EOF'
#!/bin/bash
set -eu
ifdown --force wlan0 || true
install -m 644 /run/adelaine-wlan0-roaming.conf /etc/network/interfaces.d/wlan0.conf
ip -4 addr flush dev wlan0
ifup wlan0
EOF
systemd-run --unit=adelaine-network-rollback --on-active=180 /bin/bash /run/adelaine-rollback-roaming.sh
systemd-run --unit=adelaine-network-activate --collect /bin/bash /run/adelaine-activate-roaming.sh
echo 'Reconnect at the DHCP address and run: systemctl stop adelaine-network-rollback.timer'

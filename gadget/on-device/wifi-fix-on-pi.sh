#!/bin/bash
# Run on the Pi (HDMI) when Wi-Fi will not associate. Does not print secrets.
set -euo pipefail

echo "=== regdom ==="
iw reg get || true
rfkill list || true

echo "=== NM devices ==="
nmcli dev status || true

echo "=== saved profiles (root-owned?) ==="
ls -la /etc/NetworkManager/system-connections/ 2>/dev/null || true

echo "=== reload ==="
sudo nmcli con reload
sudo systemctl restart NetworkManager
sleep 4

echo "=== scan (2.4 GHz only on Zero 2 W) ==="
nmcli -f IN-USE,SSID,SIGNAL,SECURITY dev wifi list 2>/dev/null | head -20 || echo "scan failed"

echo "=== recent NM errors ==="
journalctl -u NetworkManager -b --no-pager | tail -25

echo "If your SSID appears above, connect interactively (password hidden):"
echo "  sudo nmcli --ask dev wifi connect"
#!/bin/bash
# Wi-Fi radio summary and a fresh scan of what is nearby.
set -u
if command -v nmcli >/dev/null 2>&1; then
    nmcli radio
    echo
    nmcli -f IN-USE,SSID,SIGNAL,SECURITY,CHAN dev wifi list --rescan yes
else
    iw dev 2>/dev/null | grep Interface
    sudo iw dev wlan0 scan 2>/dev/null | awk '/SSID:/ {print}' | head -30
fi

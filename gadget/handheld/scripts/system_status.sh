#!/bin/bash
# One-screen summary of the device: uptime, net, radios, battery, storage.
set -u
echo '== uptime'; uptime
echo
echo '== network'
ip -brief -4 addr | grep -v '^lo'
if command -v nmcli >/dev/null 2>&1; then
    nmcli -t -f ACTIVE,SSID,SIGNAL,BARS dev wifi 2>/dev/null | awk -F: '$1=="yes"{printf "wifi: %s  %s%%  %s\n",$2,$3,$4}'
fi
echo
echo '== disk'
df -h --output=source,size,used,avail,pcent,target / 2>/dev/null
echo
if [ -r /sys/class/power_supply/BAT0/capacity ]; then
    echo "battery: $(cat /sys/class/power_supply/BAT0/capacity)% ($(cat /sys/class/power_supply/BAT0/status))"
fi

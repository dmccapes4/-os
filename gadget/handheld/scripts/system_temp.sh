#!/bin/bash
# CPU and board temperatures. Pi Zero exposes them through sysfs.
set -u
if [ -r /sys/class/thermal/thermal_zone0/temp ]; then
    for z in /sys/class/thermal/thermal_zone*/temp; do
        name=$(cat "$(dirname "$z")/type" 2>/dev/null)
        t=$(cat "$z")
        printf '%-20s %5.1f °C\n' "${name:-$(basename "$(dirname "$z")")}" "$(echo "$t" | awk '{print $1/1000}')"
    done
fi
if command -v vcgencmd >/dev/null 2>&1; then
    echo
    vcgencmd measure_temp
    vcgencmd get_throttled
fi

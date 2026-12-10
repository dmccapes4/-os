#!/usr/bin/env bash
# Default starter script bound to button B in /scripts/Makefile.
set -euo pipefail

SSID="$(nmcli -t -f ACTIVE,SSID dev wifi list --rescan no 2>/dev/null | awk -F: '$1=="yes"{print $2; exit}' || true)"
IP4="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
TEMP="$(vcgencmd measure_temp 2>/dev/null | cut -d= -f2 || echo 'n/a')"
MEM="$(awk '/MemTotal:/{t=$2} /MemAvailable:/{a=$2} END{if(t>0) printf "%d/%d MiB", (t-a)/1024, t/1024}' /proc/meminfo 2>/dev/null || echo 'n/a')"

printf "\n\033[1;32m=== HELLO GADGET ===\033[0m\n"
printf "  \033[1;33mHost:\033[0m   %s (%s) · %s\n" "$(hostname)" "$(uname -m)" "$(date '+%H:%M:%S')"
printf "  \033[1;33mWi-Fi:\033[0m  %s · %s\n" "${SSID:-not associated}" "${IP4:-offline}"
printf "  \033[1;33mVitals:\033[0m Temp %s · RAM %s\n" "$TEMP" "$MEM"
printf "  \033[0;36mDeck:\033[0m   /scripts/Makefile [btn-B -> hello_gadget]\n\n"

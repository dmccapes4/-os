#!/usr/bin/env bash
# Watch USB for adelaine (Pi Zero 2 W). Linux or macOS. Ctrl-C to stop.
LOG="adelaine-usb-$(date +%Y%m%d-%H%M%S).log"
OS=$(uname -s)
if [ "$OS" = Linux ] && ! command -v lsusb >/dev/null; then
  echo "lsusb not found: install the usbutils package" >&2; exit 1
fi

snapshot() {
  if [ "$OS" = Darwin ]; then
    ioreg -p IOUSB -l -w0 | awk '
      /\+-o /{n=$0; sub(/.*\+-o /,"",n); sub(/  <.*/,"",n)}
      /"idVendor" = /{v=$NF} /"idProduct" = /{p=$NF}
      /^[ |]*}[ ]*$/{if(v!=""&&p!="") printf "usb ID %04x:%04x %s\n",v,p,n; v=p=""}'
    ls /dev/cu.usbmodem* 2>/dev/null | sed 's/^/serial /'
  else
    lsusb | sed 's/^/usb /'
    ls /dev/ttyACM* 2>/dev/null | sed 's/^/serial /'
    lsblk -dnro NAME,TRAN,SIZE 2>/dev/null | awk '$2=="usb"{print "disk /dev/"$1" "$3}'
    ls /sys/class/net | grep -E '^(usb|enx)' | sed 's/^/net /'
  fi
}

hint() {
  case "$1" in
    *0a5c:2764*) echo "  -> Pi boot ROM: the board has power and data, but did NOT boot from the SD card" ;;
    *0525:a4a7*) echo "  -> Linux serial gadget: the kernel is up" ;;
    *0525:a4a2*) echo "  -> Linux ethernet gadget: the kernel is up" ;;
    *1d6b:0104*) echo "  -> Linux composite gadget: the kernel is up" ;;
  esac
}

say() { echo "$(date +%T) $*" | tee -a "$LOG"; }

prev=$(snapshot | sort)
say "watching; log: $LOG. Plug adelaine into its port marked USB (not PWR IN)."
printf '%s\n' "$prev" >>"$LOG"
printf '%s\n' "$prev" | while IFS= read -r l; do
  h=$(hint "$l"); [ -n "$h" ] && say "already connected: $l" && say "$h"
done

while sleep 1; do
  cur=$(snapshot | sort)
  [ "$cur" = "$prev" ] && continue
  comm -13 <(echo "$prev") <(echo "$cur") | while IFS= read -r l; do
    [ -n "$l" ] || continue
    say "+ $l"; h=$(hint "$l"); [ -n "$h" ] && say "$h"
  done
  comm -23 <(echo "$prev") <(echo "$cur") | while IFS= read -r l; do
    [ -n "$l" ] && say "- $l"
  done
  prev=$cur
done

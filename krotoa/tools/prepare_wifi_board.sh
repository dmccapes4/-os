#!/bin/sh
# Krotoa's own stock calibration, using ath10k's device-specific raw BDF path.
# Selection reference (RET=ePA, ATT=iPA): W-Floyd/pmaports at
# 3893b684538f28fa85656dda38a412f4b31fb774, fogona-wlan-bdf.sh.
# File-name convention: pinned Linux ath10k/core.c, fetch_board_data_api_1.
set -eu
test "$(tr -d '\000' </sys/firmware/devicetree/base/serial-number)" = ZL8324ZNRK
carrier=$(busybox strings /dev/disk/by-partlabel/utags |
          awk '/^ro\.carrier:/ {getline; print; exit}')
case "$carrier" in
    retus) name=bdwlan_fogona_epa.bin; sha=411677bd19a34eb9baba36ee5a70ac4b2192cad422defeb912bfae5422c87b8d ;;
    att|ATT) name=bdwlan_fogona_ipa.bin; sha=962b5a6829190ba8b64c84d41c29248571e8bf7ec778d5f162cc5cfaba86a686 ;;
    *) printf 'Unqualified carrier tag; refusing board selection: %s\n' "$carrier" >&2; exit 1 ;;
esac
source=/root/krotoa-radio-test/$name
test "$(stat -c %s "$source")" = 26328
printf '%s  %s\n' "$sha" "$source" | sha256sum -c -
test -d /sys/bus/platform/devices/c800000.wifi
out=/root/krotoa-radio-test/ath10k/WCN3990/hw1.0
mkdir -p "$out"
target=$out/board-snoc-c800000.wifi.bin
if test -e "$target"; then
    cmp "$source" "$target"
else
    install -m 644 "$source" "$target"
fi
printf 'carrier=%s selected=%s device=c800000.wifi\n' "$carrier" "$name"
sha256sum "$target"

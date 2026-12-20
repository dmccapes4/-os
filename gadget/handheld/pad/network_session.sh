#!/bin/bash
# Native NetworkManager UI with the existing D-pad/keyboard bridge.
set -euo pipefail
export LANG=en_US.UTF-8 TERM=xterm-256color
mode=${1:-}
case "$mode" in ''|connect|edit) ;; *) echo 'Usage: network_session.sh [connect|edit]' >&2; exit 2;; esac
nmcli radio wifi on
nmcli device wifi rescan || true
xterm -title 'Wi-Fi: A/Start Enter · B Back · Y Tab · Select Keyboard' \
    -geometry 78x28+0+0 -fa monospace -fs 10 -e /bin/bash -c '
    printf "D-pad: move | A/Start: Enter | B: Back | Y: Tab | Select: Keyboard\n"
    exec nmtui "$@"
' network-ui ${mode:+"$mode"} &
window=$!
/usr/bin/python3 /opt/gpi-pad/xterm_gamepad.py "$window" --tui &
controls=$!
cleanup() { kill "$controls" "$window" 2>/dev/null || true; }
trap cleanup EXIT INT TERM
wait "$window" || true

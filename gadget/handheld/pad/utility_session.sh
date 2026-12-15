#!/bin/bash
set -euo pipefail
[[ ${1:-} =~ ^[A-Za-z][A-Za-z0-9_-]*$ ]] || exit 2
xterm -title "make $1 — Start/Enter closes when finished" -geometry 78x28+0+0 -fa monospace -fs 10 \
  -e bash -c 'make --no-print-directory -C /scripts "$1"; result=$?; printf "\nExit %s. Press Enter to close.\n" "$result"; read -r' utility "$1" &
window=$!
python3 /opt/gpi-pad/xterm_gamepad.py "$window" --tui &
controls=$!
trap 'kill "$controls" "$window" 2>/dev/null || true' EXIT INT TERM
wait "$window" || true

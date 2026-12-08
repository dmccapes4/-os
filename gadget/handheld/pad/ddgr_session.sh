#!/bin/bash
# Launch borderless 640x480 English xterm running ddgr + w3m with GPi popup keyboard & wheel.
set -euo pipefail

export LANG=en_US.UTF-8
export BROWSER="w3m -o confirm_qq=false"

INNER_CMD='echo "=== DuckDuckGo Search (English · 4 results/page) ==="; echo "Select (or tap Flag): Keyboard / Wheel Popup  |  Flag in Popup: Enter & Drop"; echo "Results: Y/X/L/R = Open 1..4 | Start = Next 4 | B = Back/Quit | Hold Flag = Exit"; echo ""; ddgr -n 4'

xterm \
  -title "DuckDuckGo Search" \
  -geometry 78x26+0+0 \
  -fa "DejaVu Sans Mono" \
  -fs 10 \
  -bg "#0f141e" \
  -fg "#eef2f9" \
  -e bash -lc "$INNER_CMD" &
XTERM_PID=$!

/usr/bin/python3 /opt/gpi-pad/xterm_gamepad.py "$XTERM_PID" &
PAD_PID=$!

wait "$XTERM_PID" || true
kill "$PAD_PID" 2>/dev/null || true

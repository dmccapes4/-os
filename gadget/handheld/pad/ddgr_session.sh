#!/bin/bash
# Launch borderless 640x480 English xterm running ddgr + w3m with GPi gamepad mapping.
set -euo pipefail

export LANG=en_US.UTF-8
export BROWSER=w3m

INNER_CMD='echo "=== DuckDuckGo Search (English · 4 results/page) ==="; echo "Gamepad: Y/X/L/R = Open result 1..4 | A = Enter | B = Quit/Back | Home = Exit"; echo ""; ddgr -n 4'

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

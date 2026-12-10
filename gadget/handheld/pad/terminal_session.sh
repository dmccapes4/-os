#!/bin/bash
# Launch borderless 640x480 interactive shell in xterm with GPi Script Deck + OSK bridge.
set -euo pipefail

export LANG=en_US.UTF-8
export TERM=xterm-256color

BANNER='printf "\033[1;32m[gadget shell]\033[0m \033[0;36m[A,B,X,Y,R,L]:\033[0m /scripts/Makefile  \033[0;36mSelect:\033[0m Ctrl+C  \033[0;36mStart:\033[0m Enter\n\033[0;36mTap RetroFlag:\033[0m Script Deck  \033[0;36mStar+Btn:\033[0m Keyboard  \033[1;33mHold RetroFlag:\033[0m Exit\n"; exec bash -l'

xterm \
  -title "Gadget Terminal" \
  -geometry 78x26+0+0 \
  -fa "DejaVu Sans Mono" \
  -fs 10 \
  -bg "#050a07" \
  -fg "#58f08a" \
  -cr "#f0bc54" \
  -sb +si -sl 2000 \
  -e bash -c "$BANNER" &
XTERM_PID=$!

/usr/bin/python3 /opt/gpi-pad/xterm_gamepad.py "$XTERM_PID" --shell &
PAD_PID=$!

wait "$XTERM_PID" || true
kill "$PAD_PID" 2>/dev/null || true

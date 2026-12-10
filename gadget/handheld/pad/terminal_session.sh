#!/bin/bash
# Launch borderless 640x480 interactive shell in xterm + tmux (scroll & copy/paste) + OSK bridge.
set -euo pipefail

export LANG=en_US.UTF-8
export TERM=xterm-256color

INNER_CMD='printf "\033[1;32m[gadget shell]\033[0m \033[1;33mSelect:\033[0m Keyboard  \033[0;36mL/R:\033[0m Scroll/Copy  \033[1;33mX:\033[0m Paste  \033[1;33mY:\033[0m Chat\n\033[0;36mCopy mode:\033[0m A=Select Start -> D-Pad multi-line -> A=Copy (X=Paste)  \033[1;33mHold Flag:\033[0m Exit\n"; exec bash -l'

if command -v tmux >/dev/null 2>&1; then
  tmux -L gpi kill-server 2>/dev/null || true
  SHELL_LAUNCH=(tmux -L gpi -f /opt/gpi-pad/tmux.conf new-session -s main "$INNER_CMD")
else
  SHELL_LAUNCH=(bash -c "$INNER_CMD")
fi

xterm \
  -title "Gadget Terminal" \
  -geometry 78x26+0+0 \
  -fa "DejaVu Sans Mono" \
  -fs 10 \
  -bg "#050a07" \
  -fg "#58f08a" \
  -cr "#f0bc54" \
  -sb +si -sl 5000 \
  -e "${SHELL_LAUNCH[@]}" &
XTERM_PID=$!

# Supervise xterm_gamepad.py so any unexpected error never leaves Terminal without controls
(
  while kill -0 "$XTERM_PID" 2>/dev/null; do
    /usr/bin/python3 /opt/gpi-pad/xterm_gamepad.py "$XTERM_PID" --shell || true
    sleep 0.25
  done
) &
SUP_PID=$!

wait "$XTERM_PID" || true
tmux -L gpi kill-server 2>/dev/null || true
kill "$SUP_PID" 2>/dev/null || true
pkill -P "$SUP_PID" 2>/dev/null || true

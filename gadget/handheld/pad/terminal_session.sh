#!/bin/bash
# Launch borderless 640x480 interactive shell in xterm + tmux (scroll & copy/paste) + OSK bridge.
set -euo pipefail

export LANG=en_US.UTF-8
export TERM=xterm-256color

INNER_CMD='printf "Gadget Terminal: Start/A Enter | B Ctrl+C | Select Keyboard | X Paste | Y/Flag Tools | L/R Scroll\n"; exec bash --rcfile /opt/gpi-pad/terminal-init.sh -i'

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

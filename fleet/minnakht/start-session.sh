#!/bin/sh
# Stock X11 applications, sharing the normal terminal through tmux.
set -eu
export DISPLAY=:0
export XAUTHORITY=/home/dylan/.Xauthority
export XDG_RUNTIME_DIR=/run/user/1000
attempt=0
until xset q >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    test "$attempt" -le 40 || { echo 'X11 did not become ready' >&2; exit 1; }
    sleep .25
done
xsetroot -solid '#151a20'
# Resume after DPMS needs separate vendor-driver qualification.
xset s off
xset -dpms
cd /home/dylan
openbox &
manager=$!
python=/home/dylan/.local/share/minnakht-venv/bin/python
"$python" /opt/minnakht/fleet.py serve &
xterm -fa 'DejaVu Sans Mono' -fs 12 -T 'Minnakht terminal' -e tmux attach -t fleet &
wait "$manager"

#!/bin/sh
# ~/.xinitrc for minnakht — the whole UI is one app in one window.
#
# No window manager: we only ever run one program, fullscreen, forever.
# xterm is the terminal (tiny, rock-solid, 20+ years of kiosk use). If
# python exits (cleanly or via crash) the loop restarts it after a pause.
#
# Logs:
#   ~/console.err        python stderr + Textual tracebacks (via our override)
#   ~/console.textual    Textual's own per-message log (via TEXTUAL_LOG)
# We roll console.err at 256 KiB so a chatty session doesn't eat the disk.

# Screen blanking + DPMS off — the tablet lives at the desk and we want it
# always visible.
xset s off
xset -dpms
xset s noblank

# Hide the mouse cursor when idle (touch-only UI; cursor is noise).
command -v unclutter >/dev/null 2>&1 && unclutter -idle 1 -root &

LOG="$HOME/console.err"
TXLOG="$HOME/console.textual"
[ -f "$LOG" ] && [ "$(stat -c%s "$LOG")" -ge 262144 ] && mv "$LOG" "$LOG.1"

while :; do
    printf '\n=== %s start pid=%s ===\n' "$(date -Iseconds)" "$$" >> "$LOG"
    TEXTUAL_LOG="$TXLOG" xterm \
        -fullscreen \
        -fa 'DejaVu Sans Mono' -fs 11 \
        -bg black -fg '#d0d0d0' \
        -b 0 -bw 0 \
        +sb -sk \
        -xrm 'xterm*allowBoldFonts: true' \
        -xrm 'xterm*cursorBlink: false' \
        -xrm 'xterm*pointerMode: 2' \
        -e sh -c 'python -X faulthandler /usr/lib/minnakht/console.py 2>>"$0"' "$LOG"
    printf '=== %s exit code=%s ===\n' "$(date -Iseconds)" "$?" >> "$LOG"
    sleep 1
done

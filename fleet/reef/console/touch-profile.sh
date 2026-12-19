# Start only on the physical console. SSH remains an ordinary shell.
if [ -z "${DISPLAY:-}" ] && [ "$(tty)" = /dev/tty1 ]; then
    mkdir -p "$HOME/.local/state"
    startx -- :0 vt1 -nolisten tcp -nocursor >"$HOME/.local/state/reef-touch.log" 2>&1
    printf '\nTouch terminal stopped. Log: ~/.local/state/reef-touch.log\n'
fi

# Runs only on the authenticated local console. tmux preserves terminal work
# while RetroFlag opens a terminal popup containing the utility list.
if [ -n "${BASH_VERSION:-}" ] && [ -z "${DISPLAY:-}" ]; then
    case $- in
        *i*) if [ "$(tty)" = /dev/tty1 ]; then
                 if [ -z "${TMUX:-}" ]; then
                     exec tmux -f /etc/gadget-tmux.conf new-session -A -s gadget
                 fi
             fi ;;
    esac
fi

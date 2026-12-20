# Sourced only by the handheld terminal, not SSH shells.
[[ -f "$HOME/.bashrc" ]] && source "$HOME/.bashrc"
export SUDO_ASKPASS=/opt/gpi-pad/gadget_sudo_askpass.py
sudo() { /usr/bin/sudo -A "$@"; }

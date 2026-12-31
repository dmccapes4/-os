# ~/.bash_profile for minnakht — read by login shells only.
#
# On tty1 (the physical tablet screen) we auto-start X. Any other login
# (SSH, serial, chvt to tty2+) drops into a normal shell so we can debug.
#
# `exec` replaces bash with startx so when X exits the autologin cycle
# re-runs this profile and X comes back.
#
# REQUIRES: kernel built with CONFIG_VT=y + CONFIG_FB=y. The stock
# android15-8 kernel ONN shipped does not have these. See
# fleet/minnakht/kernel/README.md for the rebuild.

if [ -z "$DISPLAY" ] && [ "$(tty)" = "/dev/tty1" ]; then
    exec startx -- -nolisten tcp vt1
fi

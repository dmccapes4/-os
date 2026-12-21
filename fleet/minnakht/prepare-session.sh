#!/bin/sh
# X11's normal local authentication, with no TCP listener or xhost exception.
set -eu
install -d -m 700 -o dylan -g dylan /run/user/1000
cookie=$(mcookie)
runuser -u dylan -- xauth -f /home/dylan/.Xauthority add :0 MIT-MAGIC-COOKIE-1 "$cookie"

#!/bin/bash
# Show recent login attempts on this device, both successful and failed.
set -u
echo '== last logins'
last -n 15 2>/dev/null | head -20
echo
echo '== failed authentication (sshd, sudo)'
if command -v journalctl >/dev/null; then
    journalctl -b --no-pager _SYSTEMD_UNIT=ssh.service _SYSTEMD_UNIT=sudo 2>/dev/null \
        | grep -iE 'fail|invalid|denied|refused' | tail -20
else
    grep -iE 'fail|invalid|denied|refused' /var/log/auth.log 2>/dev/null | tail -20
fi

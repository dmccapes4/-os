#!/bin/sh
# Native Linux login and GPi hardware shutdown; no password or PAM replacement.
set -eu
test "$(id -u)" -eq 0
python3 - <<'PY'
from pathlib import Path
import re
p=Path('/etc/login.defs');data=p.read_text()
data=re.sub(r'^LOGIN_KEEP_USERNAME\s+.*\n?', '', data, flags=re.M)
for comment in ('# Retain the preselected account after a mistyped password.',
                '# Keep the preselected console account after a mistyped password.'):
    data=data.replace(comment+'\n','')
p.write_text(data.rstrip()+'\n\n# Retain the preselected account after a mistyped password.\nLOGIN_KEEP_USERNAME yes\n')
PY
config=/boot/firmware/config.txt
test -f "$config"
grep -q '^gpio=27=op,dh' "$config" || { echo 'Expected GPi power-hold configuration is missing' >&2; exit 1; }
if ! grep -q '^dtoverlay=gpio-poweroff,gpiopin=27,active_low=1' "$config"; then
    printf '\n# Release the GPi power hold only after Linux finishes shutdown.\ndtoverlay=gpio-poweroff,gpiopin=27,active_low=1\n' >> "$config"
fi
mkdir -p /etc/systemd/logind.conf.d
printf '[Login]\nHandlePowerKey=poweroff\nHandlePowerKeyLongPress=poweroff\n' > /etc/systemd/logind.conf.d/gadget-power.conf
echo 'Login and shutdown configuration installed. GPIO power-off takes effect after reboot.'

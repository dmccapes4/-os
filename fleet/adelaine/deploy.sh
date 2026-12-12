#!/bin/bash
# Install Adelaine capture + media CGI on the Pi (root@10.0.0.241).
# Uses tar-over-ssh (DietPi image has no sftp-server for scp).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
HOST="${ADELAINE_HOST:-10.0.0.241}"
KEY="${ADELAINE_KEY:-$HOME/.ssh/id_adelaine}"
SSH=(ssh -i "$KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -F /dev/null "root@$HOST")

echo "Deploying Adelaine media stack to root@$HOST"

tar -C "$ROOT" -czf - \
	bin/adelaine-capture \
	bin/adelaine-led \
	bin/media.cgi \
	systemd/adelaine-capture.service \
	systemd/adelaine-capture.timer \
	lighttpd/99-adelaine-media.conf \
	etc/adelaine.conf \
| "${SSH[@]}" 'set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
mkdir -p /tmp/adelaine-deploy
tar -C /tmp/adelaine-deploy -xzf -
command -v uvcdynctrl >/dev/null || apt-get install -y uvcdynctrl
install -d -m 755 -o root -g www-data /var/lib/adelaine /var/lib/adelaine/images
install -d -m 755 /usr/local/libexec/adelaine
install -m 755 /tmp/adelaine-deploy/bin/adelaine-capture /usr/local/sbin/adelaine-capture
install -m 755 /tmp/adelaine-deploy/bin/adelaine-led /usr/local/sbin/adelaine-led
install -m 755 /tmp/adelaine-deploy/bin/media.cgi /usr/local/libexec/adelaine/media.cgi
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-capture.service /etc/systemd/system/adelaine-capture.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-capture.timer /etc/systemd/system/adelaine-capture.timer
install -m 644 /tmp/adelaine-deploy/lighttpd/99-adelaine-media.conf /etc/lighttpd/conf-available/99-adelaine-media.conf
ln -sfn ../conf-available/99-adelaine-media.conf /etc/lighttpd/conf-enabled/99-adelaine-media.conf
# Preserve an existing conf; install default only if missing
if [[ ! -f /etc/adelaine.conf ]]; then
  install -m 644 /tmp/adelaine-deploy/etc/adelaine.conf /etc/adelaine.conf
fi
[[ -f /var/lib/adelaine/next_id ]] || printf "1\n" >/var/lib/adelaine/next_id
chmod 755 /var/lib/adelaine /var/lib/adelaine/images
chgrp -R www-data /var/lib/adelaine
lighttpd -tt -f /etc/lighttpd/lighttpd.conf
systemctl daemon-reload
systemctl enable --now adelaine-capture.timer
systemctl restart lighttpd
/usr/local/sbin/adelaine-led || true
systemctl start adelaine-capture.service || true
sleep 1
echo "camera_led=$(awk -F= "/^camera_led=/{print \$2}" /etc/adelaine.conf)"
uvcdynctrl -d /dev/video0 -g "LED1 Mode" 2>/dev/null || true
systemctl --no-pager --full status adelaine-capture.timer lighttpd | sed -n "1,40p"
'

echo "Done."
echo "  LED off:  ssh -i $KEY root@$HOST adelaine-led off"
echo "  LED on:   ssh -i $KEY root@$HOST adelaine-led on"
echo "  latest:   curl -sI http://$HOST/media/latest"

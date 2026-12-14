#!/bin/bash
# Install Adelaine stack on the Pi (tar-over-ssh; DietPi has no sftp-server).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
HOST="${ADELAINE_HOST:-10.0.0.241}"
KEY="${ADELAINE_KEY:-$HOME/.ssh/id_adelaine}"
SSH=(ssh -i "$KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -F /dev/null "root@$HOST")

echo "Deploying Adelaine stack to root@$HOST"

tar -C "$ROOT" -czf - \
	bin/adelaine-capture \
	bin/adelaine-led \
	bin/adelaine-ctl \
	bin/adelaine-net \
	bin/adelaine-ble-agent \
	bin/adelaine-boot \
	bin/adelaine-display \
	bin/adelaine-display-install \
	bin/adelaine-grafo-pair \
	bin/media.cgi \
	bin/control.cgi \
	systemd/adelaine-capture.service \
	systemd/adelaine-capture.timer \
	systemd/adelaine-camera.path \
	systemd/adelaine-camera.service \
	systemd/adelaine-ble.service \
	systemd/adelaine-boot.service \
	systemd/adelaine-display.service \
	systemd/adelaine-grafo.service \
	systemd/adelaine-led-boot.service \
	systemd/lighttpd-adelaine-privileges.conf \
	lighttpd/99-adelaine-media.conf \
	etc/adelaine.conf \
	sudoers.d/adelaine-ctl \
| "${SSH[@]}" 'set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
mkdir -p /tmp/adelaine-deploy
tar -C /tmp/adelaine-deploy -xzf -
command -v uvcdynctrl >/dev/null || apt-get install -y uvcdynctrl
command -v rfkill >/dev/null || apt-get install -y rfkill
command -v ffmpeg >/dev/null || apt-get install -y ffmpeg
dpkg -s python3-dbus >/dev/null 2>&1 || apt-get install -y python3-dbus python3-gi
install -d -m 755 -o root -g www-data /var/lib/adelaine /var/lib/adelaine/images
if [[ -e /dev/video0 ]]; then printf 'present\n' > /var/lib/adelaine/camera_state; else printf 'absent\n' > /var/lib/adelaine/camera_state; fi
chown root:www-data /var/lib/adelaine/camera_state
chmod 644 /var/lib/adelaine/camera_state
install -d -m 755 /usr/local/libexec/adelaine
install -m 755 /tmp/adelaine-deploy/bin/adelaine-capture /usr/local/sbin/adelaine-capture
install -m 755 /tmp/adelaine-deploy/bin/adelaine-led /usr/local/sbin/adelaine-led
install -m 755 /tmp/adelaine-deploy/bin/adelaine-ctl /usr/local/sbin/adelaine-ctl
install -m 755 /tmp/adelaine-deploy/bin/adelaine-net /usr/local/sbin/adelaine-net
install -m 755 /tmp/adelaine-deploy/bin/adelaine-ble-agent /usr/local/sbin/adelaine-ble-agent
install -m 755 /tmp/adelaine-deploy/bin/adelaine-boot /usr/local/sbin/adelaine-boot
install -m 755 /tmp/adelaine-deploy/bin/adelaine-display /usr/local/sbin/adelaine-display
install -m 755 /tmp/adelaine-deploy/bin/adelaine-display-install /usr/local/sbin/adelaine-display-install
install -m 755 /tmp/adelaine-deploy/bin/adelaine-grafo-pair /usr/local/sbin/adelaine-grafo-pair
install -m 755 /tmp/adelaine-deploy/bin/media.cgi /usr/local/libexec/adelaine/media.cgi
install -m 755 /tmp/adelaine-deploy/bin/control.cgi /usr/local/libexec/adelaine/control.cgi
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-capture.service /etc/systemd/system/adelaine-capture.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-capture.timer /etc/systemd/system/adelaine-capture.timer
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-camera.path /etc/systemd/system/adelaine-camera.path
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-camera.service /etc/systemd/system/adelaine-camera.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-ble.service /etc/systemd/system/adelaine-ble.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-boot.service /etc/systemd/system/adelaine-boot.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-display.service /etc/systemd/system/adelaine-display.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-grafo.service /etc/systemd/system/adelaine-grafo.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-led-boot.service /etc/systemd/system/adelaine-led-boot.service
install -d -m 755 /etc/systemd/system/lighttpd.service.d
install -m 644 /tmp/adelaine-deploy/systemd/lighttpd-adelaine-privileges.conf \
  /etc/systemd/system/lighttpd.service.d/20-adelaine-privileges.conf
install -m 644 /tmp/adelaine-deploy/lighttpd/99-adelaine-media.conf /etc/lighttpd/conf-available/99-adelaine-media.conf
ln -sfn ../conf-available/99-adelaine-media.conf /etc/lighttpd/conf-enabled/99-adelaine-media.conf
install -d -m 755 /etc/sudoers.d
install -m 440 /tmp/adelaine-deploy/sudoers.d/adelaine-ctl /etc/sudoers.d/adelaine-ctl
visudo -cf /etc/sudoers.d/adelaine-ctl
if [[ ! -f /etc/adelaine.conf ]]; then
  install -m 644 /tmp/adelaine-deploy/etc/adelaine.conf /etc/adelaine.conf
fi
[[ -f /var/lib/adelaine/next_id ]] || printf "1\n" >/var/lib/adelaine/next_id
chmod 755 /var/lib/adelaine /var/lib/adelaine/images
chgrp -R www-data /var/lib/adelaine
lighttpd -tt -f /etc/lighttpd/lighttpd.conf
systemctl daemon-reload
systemctl enable --now adelaine-boot.service adelaine-ble.service adelaine-camera.path adelaine-led-boot.service lighttpd.service
systemctl enable adelaine-grafo.service
systemctl restart lighttpd
/usr/local/sbin/adelaine-net status
systemctl --no-pager --full status adelaine-boot.service adelaine-ble.service adelaine-camera.path lighttpd | sed -n "1,40p"
'

echo "Done. Expect http://$HOST/media/latest when Breakdown + static IPv4 are up."
echo "SPI next: run /usr/local/sbin/adelaine-display-install after fitting the OSOYOO board."
echo "Then enable the boot view with: systemctl enable --now adelaine-display.service"

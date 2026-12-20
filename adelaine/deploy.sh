#!/bin/bash
# Install Adelaine stack on the Pi (tar-over-ssh; DietPi has no sftp-server).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
HOST="${ADELAINE_HOST:-10.0.0.241}"
KEY="${ADELAINE_KEY:-$HOME/.ssh/id_adelaine}"
SSH=(ssh -i "$KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -F /dev/null "root@$HOST")

"${SSH[@]}" 'mkdir -p /usr/local/lib/fleet; cat > /usr/local/lib/fleet/make_targets.py; chmod 755 /usr/local/lib/fleet/make_targets.py' < "$ROOT/common/make_targets.py"

echo "Deploying Adelaine stack to root@$HOST"

tar -C "$ROOT" -czf - \
	bin/adelaine-capture \
	bin/adelaine-led \
	bin/adelaine-ctl \
	bin/adelaine-net \
	bin/adelaine-ble-agent \
	bin/adelaine-boot \
	bin/adelaine-export \
	bin/adelaine-visit \
	bin/adelaine-device \
	bin/adelaine-camera-worker \
	bin/adelaine-camera-device \
	bin/adelaine-camera-test \
	Makefile \
	install-recovery.sh \
	etc/90-adelaine-camera.rules \
	bin/adelaine-display \
	bin/adelaine-display-prepare \
	bin/adelaine-display-install \
	bin/adelaine-grafo-pair \
	bin/adelaine-bluetooth-ready \
	bin/adelaine-grafo-connect \
	install-network-recovery.sh \
	activate-network-roaming.sh \
	etc/wlan0-roaming.conf \
	systemd/adelaine-bluetooth-ready.service \
	systemd/adelaine-grafo.timer \
	systemd/adelaine-capture.service \
	systemd/adelaine-capture.timer \
	systemd/adelaine-camera.path \
	systemd/adelaine-camera-worker.service \
	systemd/adelaine-ble.service \
	systemd/adelaine-boot.service \
	systemd/adelaine-visit.service \
	systemd/adelaine-display.service \
	systemd/adelaine-grafo.service \
	systemd/adelaine-led-boot.service \
	etc/adelaine.conf \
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
install -m 755 /tmp/adelaine-deploy/bin/adelaine-export /usr/local/sbin/adelaine-export
install -m 755 /tmp/adelaine-deploy/bin/adelaine-visit /usr/local/sbin/adelaine-visit
install -m 755 /tmp/adelaine-deploy/bin/adelaine-device /usr/local/sbin/adelaine-device
install -m 755 /tmp/adelaine-deploy/bin/adelaine-camera-worker /usr/local/sbin/adelaine-camera-worker
install -m 755 /tmp/adelaine-deploy/bin/adelaine-display /usr/local/sbin/adelaine-display
install -m 755 /tmp/adelaine-deploy/bin/adelaine-display-prepare /usr/local/sbin/adelaine-display-prepare
install -m 755 /tmp/adelaine-deploy/bin/adelaine-display-install /usr/local/sbin/adelaine-display-install
install -m 755 /tmp/adelaine-deploy/bin/adelaine-grafo-pair /usr/local/sbin/adelaine-grafo-pair
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-capture.service /etc/systemd/system/adelaine-capture.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-capture.timer /etc/systemd/system/adelaine-capture.timer
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-camera.path /etc/systemd/system/adelaine-camera.path
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-camera-worker.service /etc/systemd/system/adelaine-camera.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-ble.service /etc/systemd/system/adelaine-ble.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-boot.service /etc/systemd/system/adelaine-boot.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-visit.service /etc/systemd/system/adelaine-visit.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-display.service /etc/systemd/system/adelaine-display.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-grafo.service /etc/systemd/system/adelaine-grafo.service
install -m 644 /tmp/adelaine-deploy/systemd/adelaine-led-boot.service /etc/systemd/system/adelaine-led-boot.service
if [[ ! -f /etc/adelaine.conf ]]; then
  install -m 644 /tmp/adelaine-deploy/etc/adelaine.conf /etc/adelaine.conf
fi
[[ -f /var/lib/adelaine/next_id ]] || printf "1\n" >/var/lib/adelaine/next_id
chmod 755 /var/lib/adelaine /var/lib/adelaine/images
chgrp -R www-data /var/lib/adelaine
systemctl daemon-reload
systemctl stop adelaine-camera.path
systemctl disable --now adelaine-capture.timer
systemctl stop adelaine-capture.service adelaine-camera.service
systemctl disable --now lighttpd.service
bash /tmp/adelaine-deploy/install-recovery.sh
systemd-run --unit=adelaine-network-install --collect --wait /bin/bash /tmp/adelaine-deploy/install-network-recovery.sh
systemctl enable --now adelaine-boot.service adelaine-ble.service adelaine-camera.path adelaine-led-boot.service
systemctl enable --now adelaine-grafo.timer
/usr/local/sbin/adelaine-net status
systemctl --no-pager --full status adelaine-boot.service adelaine-ble.service adelaine-camera.path | sed -n "1,40p"
'

echo "Done. Retrieve images over SSH from root@$HOST. HTTP service is retired."
echo "Display overlay unchanged. Use the hardware-specific instructions in fleet/adelaine."

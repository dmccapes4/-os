#!/bin/bash
# Run from the staged fleet/adelaine directory on Adelaine, as root.
set -euo pipefail
cd "$(dirname "$0")"
test "$(id -u)" = 0
backup=$(mktemp -d /var/backups/adelaine-recovery-20261214.XXXXXX)
put() {
    local src=$1 dest=$2 mode=$3
    if [[ -e "$dest" ]]; then cp --parents -a "$dest" "$backup/"; fi
    install -D -m "$mode" "$src" "$dest"
    sha256sum "$dest" >> "$backup/installed.sha256"
}
command -v make >/dev/null || apt-get install -y --no-install-recommends make
systemctl stop adelaine-camera.path adelaine-camera.service
for name in adelaine-camera-worker adelaine-camera-device adelaine-camera-test adelaine-device adelaine-display; do
    put "bin/$name" "/usr/local/sbin/$name" 755
done
put systemd/adelaine-camera.path /etc/systemd/system/adelaine-camera.path 644
put systemd/adelaine-camera-worker.service /etc/systemd/system/adelaine-camera.service 644
put etc/90-adelaine-camera.rules /etc/udev/rules.d/90-adelaine-camera.rules 644
put Makefile /scripts/adelaine.mk 644
if [[ ! -f /scripts/Makefile ]]; then
    printf 'include /scripts/adelaine.mk\n' >/scripts/Makefile
elif ! grep -q '^include /scripts/adelaine.mk$' /scripts/Makefile; then
    cp --parents -a /scripts/Makefile "$backup/"
    printf '\ninclude /scripts/adelaine.mk\n' >>/scripts/Makefile
fi
[[ -e /root/Makefile ]] || ln -s /scripts/Makefile /root/Makefile
udevadm control --reload-rules
udevadm trigger --subsystem-match=video4linux
udevadm settle
systemctl daemon-reload
systemctl enable --now adelaine-camera.path
echo "Installed recovery utilities; backups: $backup"
make -s -C /scripts help

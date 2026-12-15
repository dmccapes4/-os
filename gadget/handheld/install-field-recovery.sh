#!/bin/bash
# Narrow repair deployment; no package installation or full handheld reinstall.
set -euo pipefail
cd "$(dirname "$0")"
test "$(id -u)" = 0
install -D -m 755 ../../fleet/common/make_targets.py /usr/local/lib/fleet/make_targets.py
backup=$(mktemp -d /var/backups/gadget-field-recovery-20261214.XXXXXX)
put() {
    local src=$1 dest=$2 mode=$3
    if [[ -e "$dest" ]]; then
        mkdir -p "$backup$(dirname "$dest")"
        cp -a "$dest" "$backup$dest"
    fi
    install -D -m "$mode" "$src" "$dest"
    sha256sum "$dest" >> "$backup/installed.sha256"
}
for name in osk_popup.py xterm_gamepad.py radio_deck.py gadget_sudo_askpass.py terminal_popup.py terminal-init.sh terminal_session.sh network_session.sh make_menu.py utility_session.sh; do
    put "pad/$name" "/opt/gpi-pad/$name" 755
done
for name in launcher.py wifi_nm.py system_ops.py; do put "menu/$name" "/opt/gpi-menu/$name" 644; done
for name in adelaine_ble_cmd.py adelaine_le.py adelaine.sh; do
    put "scripts/$name" "/scripts/$name" 755
    chown dylan:dylan "/scripts/$name"
done
put scripts/network.mk /scripts/network.mk 644
if ! grep -q "^include /scripts/network.mk$" /scripts/Makefile; then
    cp -a /scripts/Makefile "$backup/Makefile.before-network-include"
    printf "\ninclude /scripts/network.mk\n" >> /scripts/Makefile
fi
put system/50-gadget-network.rules /etc/polkit-1/rules.d/40-gadget-network.rules 644
[[ -e /etc/adelaine-ble-address ]] || put system/adelaine-ble-address /etc/adelaine-ble-address 644
put system/gpi-bluetooth-ready /usr/local/sbin/gpi-bluetooth-ready 755
mkdir -p /etc/systemd/system/gpi-bluetooth-boot.service.d
printf '[Service]\nExecStart=\nExecStart=/usr/local/sbin/gpi-bluetooth-ready\n' > /tmp/gpi-bluetooth-recovery.conf
put /tmp/gpi-bluetooth-recovery.conf /etc/systemd/system/gpi-bluetooth-boot.service.d/recovery.conf 644
systemctl daemon-reload
systemctl restart gpi-bluetooth-boot.service
echo "Repair installed; backups: $backup"
echo 'Reopen Terminal for new keyboard and sudo prompt; restart the launcher to reload network controls.'

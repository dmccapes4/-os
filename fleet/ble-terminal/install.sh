#!/bin/sh
# Install the Linux GATT/SSH provider. No Wi-Fi or camera dependencies.
set -eu
test "$(id -u)" -eq 0 || { echo 'Run as root on the target device' >&2; exit 1; }
name=${1:?Usage: install.sh SHORT_FLEET_NAME}
case "$name" in *[!a-zA-Z0-9_-]*|'') echo 'Invalid fleet name' >&2; exit 1;; esac
test "${#name}" -le 26
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
python3 -c 'import dbus, gi'
mkdir -p /opt/fleet-ble
for file in protocol.py server.py client.py requirements.txt; do
    install -m 644 "$source_dir/$file" "/opt/fleet-ble/$file"
done
python3 -m venv --system-site-packages --without-pip /opt/fleet-ble/.venv
install -m 644 "$source_dir/fleet-ble-terminal.service" /etc/systemd/system/fleet-ble-terminal.service
mkdir -p /etc/systemd/system/fleet-ble-terminal.service.d
printf '[Service]\nExecStart=\nExecStart=/opt/fleet-ble/.venv/bin/python /opt/fleet-ble/server.py --name %s\n' "$name" \
    > /etc/systemd/system/fleet-ble-terminal.service.d/name.conf
systemctl daemon-reload
systemctl enable --now fleet-ble-terminal.service
systemctl --no-pager status fleet-ble-terminal.service

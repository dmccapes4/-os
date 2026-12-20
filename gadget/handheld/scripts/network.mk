.PHONY: wifi wifi-saved wifi-edit ble
wifi:
	nmcli radio wifi on
	nmcli -f IN-USE,SSID,SIGNAL,SECURITY device wifi list --rescan yes
wifi-saved:
	nmcli -f NAME,TYPE,AUTOCONNECT connection show
wifi-edit:
	nmtui
ble:
	bluetoothctl --timeout 10 scan on

.PHONY: help targets status disk usb logs ble-saved edit-tools
help:
	python3 /usr/local/lib/fleet/make_targets.py /scripts
targets:
	python3 /usr/local/lib/fleet/make_targets.py /scripts --json
status:
	ip -brief address
	nmcli device status
	bluetoothctl show
disk:
	df -h /
usb:
	lsusb
logs:
	journalctl -b -p warning -n 40 --no-pager
ble-saved:
	bluetoothctl devices Paired
edit-tools:
	nano /opt/gpi-pad/xterm_gamepad.py

.PHONY: ble-scan adelaine-status adelaine-hotspot adelaine-grafo
ble-scan: ble
adelaine-status:
	python3 /scripts/adelaine_ble_cmd.py device-status
adelaine-hotspot:
	python3 /scripts/adelaine_ble_cmd.py hotspot
adelaine-grafo:
	python3 /scripts/adelaine_ble_cmd.py grafo-connect

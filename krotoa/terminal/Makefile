.DEFAULT_GOAL := help
.PHONY: help status hotspot-on hotspot-off hotspot-logs wifi bluetooth
help:
	python3 /usr/local/lib/fleet/make_targets.py /scripts
status:
	/usr/local/sbin/krotoa-hotspot-ctl status --json
	nmcli device status
hotspot-on:
	/usr/local/sbin/krotoa-hotspot-ctl on
hotspot-off:
	/usr/local/sbin/krotoa-hotspot-ctl off
hotspot-logs:
	journalctl -u krotoa-hotspot.service -n 30 --no-pager
wifi:
	nmcli device wifi list --rescan yes
bluetooth:
	bluetoothctl

.PHONY: targets wifi-saved wifi-edit ble-scan ble-saved disk usb logs
targets:
	python3 /usr/local/lib/fleet/make_targets.py /scripts --json
wifi-saved:
	nmcli -f NAME,TYPE,AUTOCONNECT connection show
wifi-edit:
	nmtui
ble-scan:
	bluetoothctl --timeout 10 scan on
ble-saved:
	bluetoothctl devices Paired
disk:
	df -h /
usb:
	lsusb
logs:
	journalctl -b -p warning -n 40 --no-pager

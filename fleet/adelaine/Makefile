.DEFAULT_GOAL := help
.PHONY: help status camera-start camera-stop camera-interval camera-test camera-logs wifi wifi-saved wifi-auto grafo ble screen-on screen-off
INTERVAL ?= 1
help:
	python3 /usr/local/lib/fleet/make_targets.py /scripts
status:
	/usr/local/sbin/adelaine-ctl status
camera-start:
	/usr/local/sbin/adelaine-device camera-start
camera-stop:
	/usr/local/sbin/adelaine-device camera-stop
camera-interval:
	/usr/local/sbin/adelaine-device camera-interval $(INTERVAL)
camera-test:
	/usr/local/sbin/adelaine-camera-test
camera-logs:
	journalctl -u adelaine-camera.service -n 60 --no-pager
wifi:
	/usr/local/sbin/adelaine-net scan-table
wifi-saved:
	/usr/local/sbin/adelaine-net saved
wifi-auto:
	/usr/local/sbin/adelaine-net auto
grafo:
	/usr/local/sbin/adelaine-grafo-connect
ble:
	bluetoothctl show
	systemctl status adelaine-ble.service --no-pager
screen-on:
	/usr/local/sbin/adelaine-device screen-on
screen-off:
	/usr/local/sbin/adelaine-device screen-off

.PHONY: targets disk usb logs ble-scan ble-saved wifi-edit
targets:
	python3 /usr/local/lib/fleet/make_targets.py /scripts --json
disk:
	df -h /
usb:
	lsusb
logs:
	journalctl -b -p warning -n 40 --no-pager
ble-scan:
	bluetoothctl --timeout 10 scan on
ble-saved:
	bluetoothctl devices Paired
wifi-edit:
	dietpi-config

.PHONY: camera-schedule
camera-schedule:
	@grep -E '^(capture_interval|capture_timezone|night_capture|night_start_hour|night_end_hour)=' /etc/adelaine.conf
	@cat /var/lib/adelaine/camera_state
	@if test -f /var/lib/adelaine/next_capture_at; then date -d @$$(cat /var/lib/adelaine/next_capture_at); fi

.PHONY: photo
## photo: Capture one image and show it on the local screen
photo:
	/usr/local/sbin/adelaine-snapshot

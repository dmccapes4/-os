.DEFAULT_GOAL := help
PYTHON ?= python3
.PHONY: help test install-camera status
help: ## List camera BLE utility targets
	@awk 'BEGIN {FS=":.*## "} /^[a-z-]+:.*## / {printf "%-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
test: ## Test camera commands, immutable image IDs and bounded chunks
	$(PYTHON) -m unittest discover -s ../tests -p 'test_ble_*.py'
install-camera: test ## Enable camera BLE on the existing Armbian capture setup (run as root)
	test "$$(id -u)" -eq 0
	command -v ffmpeg
	test -x /usr/local/sbin/adelaine-device
	test -d /var/lib/adelaine/images
	install -d /usr/local/lib/adelaine-ble /etc/systemd/system/adelaine-ble.service.d
	install -m 644 camera_commands.py command_dispatch.py /usr/local/lib/adelaine-ble/
	install -m 755 ../bin/adelaine-ble-agent /usr/local/sbin/
	install -m 644 camera.conf /etc/systemd/system/adelaine-ble.service.d/
	systemctl daemon-reload
	systemctl restart adelaine-ble.service
	systemctl --no-pager status adelaine-ble.service
status: ## Show service errors and Bluetooth state without changing radios
	systemctl --no-pager status adelaine-ble.service
	journalctl -u adelaine-ble.service -n 30 --no-pager
	bluetoothctl show

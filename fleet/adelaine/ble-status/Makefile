.DEFAULT_GOAL := help
PYTHON ?= python3
.PHONY: help test install-camera status
help: ## List camera BLE utility targets
	@awk 'BEGIN {FS=":.*## "} /^[a-z-]+:.*## / {printf "%-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
test: ## Test camera commands, immutable image IDs and bounded chunks
	$(PYTHON) -m unittest discover -s ../tests -p 'test_ble_*.py'
install-camera: test ## Enable camera BLE on the existing Armbian capture setup (run as root)
	@echo 'Custom GATT installer retired; use fleet/blessh prepare/probe/activate.' >&2
	@exit 64

status: ## Show service errors and Bluetooth state without changing radios
	systemctl --no-pager status adelaine-ble.service
	journalctl -u adelaine-ble.service -n 30 --no-pager
	bluetoothctl show

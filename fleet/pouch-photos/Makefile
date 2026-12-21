.DEFAULT_GOAL := help
PYTHON ?= python3
.PHONY: help test install status latest thumbnail capture photos upload-latest upload-thumbnail upload-capture browse-remote
help: ## List local BLE and LTE relay utilities
	@awk 'BEGIN {FS=":.*## "} /^[a-z-]+:.*## / {printf "%-20s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
test: ## Test durable capture/upload behavior without radios or internet
	$(PYTHON) -m unittest discover -s tests
install: ## Install source utilities on Kangaroo Pouch; does not flash or start a hotspot
	test "$$(hostname)" = kangaroo-pouch
	$(PYTHON) -c 'import dbus'
	$(PYTHON) configure-bluetooth.py
	install -d /usr/local/lib/pouch-photos /etc/pouch-photos /opt/pouch-photos-source
	install -m 755 pouch-photos pouch-adelaine /usr/local/bin/
	install -m 644 ../../gadget/kali/gadget-adelaine /usr/local/lib/pouch-photos/adelaine_camera.py
	install -m 644 ../../gadget/handheld/scripts/adelaine_le.py ../../gadget/handheld/scripts/adelaine_bluez.py /usr/local/lib/pouch-photos/
	install -m 644 ../../krotoa/photo_service/requests_queue.py /usr/local/lib/pouch-photos/
	install -m 644 pouch-photos.service /etc/systemd/system/
	systemctl daemon-reload
status: ## Show relay, modem and Bluetooth state
	systemctl --no-pager status pouch-photos.service
	mmcli -m any
	bluetoothctl show
latest: ## Retrieve latest full JPEG locally over BLE, even without LTE
	pouch-adelaine latest
thumbnail: ## Retrieve latest 320x240 preview locally over BLE
	pouch-adelaine thumbnail
capture: ## Capture once and retrieve a local preview over BLE
	pouch-adelaine capture --thumbnail
photos: ## List stored photo IDs locally over BLE
	pouch-adelaine list
upload-latest: ## Queue an LTE request to fetch and upload the latest original
	pouch-photos latest
upload-thumbnail: ## Queue an LTE request to fetch and upload the latest preview
	pouch-photos thumbnail
upload-capture: ## Queue one capture and thumbnail upload over LTE
	pouch-photos capture --thumbnail
browse-remote: ## Request a catalog page through LTE
	pouch-photos list

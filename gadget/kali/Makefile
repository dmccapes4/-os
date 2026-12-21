CC ?= cc
CFLAGS ?= -O2 -Wall -Wextra -Werror

.PHONY: help test install install-tools apply status wifi bluetooth keyboard capture latest thumbnail capture-thumbnail photos update deploy
PYTHON ?= python3
help: ## Show utility commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-z_-]+:.*## / {printf "%-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

gadget-pad: gadget-pad.c
	$(CC) $(CFLAGS) -o $@ $<

gadget-keyboard: gadget-keyboard.c
	$(CC) $(CFLAGS) -o $@ $<

test: gadget-pad gadget-keyboard ## Verify controller translation and keyboard without devices or root
	./gadget-pad --self-test
	./gadget-keyboard --self-test
	$(PYTHON) -m unittest discover -s . -p 'test_*.py'

install: test install-tools ## Install console input and authenticated controller login
	install -m 755 gadget-pad /usr/local/bin/gadget-pad
	install -m 755 gadget-keyboard /usr/local/bin/gadget-keyboard
	install -m 755 gadget gadget-menu gadget-wifi gadget-utility gadget-grafo gadget-adelaine /usr/local/bin/
	install -d /usr/local/lib/gadget
	install -m 644 adelaine_le.py /usr/local/lib/gadget/adelaine_le.py
	install -d /usr/local/libexec
	install -m 755 gadget-tool-window /usr/local/libexec/
	install -d /usr/local/share/gadget
	install -m 644 gadget-pad.c /usr/local/share/gadget/
	install -m 644 gadget-keyboard.c fbkeyboard-LICENSE /usr/local/share/gadget/
	install -m 644 gadget-console.sh /etc/profile.d/gadget-console.sh
	install -m 644 gadget-tmux.conf /etc/gadget-tmux.conf
	install -m 644 gadget-pad.service /etc/systemd/system/gadget-pad.service
	install -m 644 gadget-keyboard.service /etc/systemd/system/gadget-keyboard.service
	install -d /etc/systemd/system/getty@tty1.service.d
	install -m 644 controller-login.conf /etc/systemd/system/getty@tty1.service.d/controller-login.conf
	install -m 644 gadget-console.issue /etc/gadget-console.issue
	install -m 644 gadget-grafo.service gadget-grafo.timer /etc/systemd/system/
	systemctl daemon-reload
	systemctl enable --now gadget-pad.service gadget-grafo.timer
	systemctl enable --now gadget-keyboard.service
	sh configure-console.sh

install-tools: ## Install only inspectable utilities; keep the active controller running
	install -m 755 gadget-menu gadget-utility gadget-adelaine /usr/local/bin/
	install -d /usr/local/lib/gadget
	install -m 644 adelaine_le.py /usr/local/lib/gadget/
	install -m 644 adelaine_bluez.py /usr/local/lib/gadget/

apply: ## Rebuild natively, test, install and restart console input
	$(MAKE) -B gadget-pad gadget-keyboard
	$(MAKE) install
	systemctl restart gadget-keyboard.service gadget-pad.service

update: ## Apply updated source files already copied to Gadget
	sudo -n $(MAKE) apply

deploy: test ## Copy source to DEVICE=user@host, test and apply on Gadget
	./deploy.sh "$(DEVICE)"

status: ## Show addresses and controller service state
	ip -brief address
	systemctl --no-pager status gadget-pad.service

wifi: ## Scan visible Wi-Fi networks (does not connect or change profiles)
	sudo iw dev wlan0 scan

bluetooth: ## Open the standard Bluetooth management console
	bluetoothctl

menu: ## Open the terminal utility list
	gadget-menu

keyboard: ## Toggle the bottom console keyboard; X also works before login
	sudo -n systemctl kill --kill-whom=main --signal=SIGUSR1 gadget-keyboard.service

terminal: ## Open a standard shell
	gadget-utility terminal

processes: ## Inspect CPU, memory and running processes
	gadget-utility processes

files: ## List files, permissions and sizes in the home directory
	gadget-utility files

notes: ## Edit notes in nano
	gadget-utility editor

network: ## Show addresses, routes and active connections
	gadget-utility network

ble-scan: ## Scan nearby Bluetooth devices
	gadget-utility ble-scan

logs: ## Show boot warnings and errors
	gadget-utility logs

services: ## Show failed and running services
	gadget-utility services

storage: ## Show disks and free space
	gadget-utility storage

updates: ## List available package updates (does not install them)
	gadget-utility updates

grafo: ## Reconnect the saved Grafo keyboard
	sudo -n /usr/local/bin/gadget-grafo connect

grafo-status: ## Show saved Grafo pairing and connection status
	gadget-grafo status

adelaine: ## Connect to Adelaine over BLE and read status
	/usr/local/bin/gadget-adelaine status

capture: ## Take and retrieve one photo over BLE; no shared Wi-Fi required
	/usr/local/bin/gadget-adelaine capture

latest: ## Retrieve Adelaine's latest complete JPEG over BLE
	/usr/local/bin/gadget-adelaine latest

thumbnail: ## Retrieve a small preview of Adelaine's latest photo over BLE
	/usr/local/bin/gadget-adelaine thumbnail

capture-thumbnail: ## Capture once and retrieve its small preview over BLE
	/usr/local/bin/gadget-adelaine capture --thumbnail

photos: ## List the newest stored photo IDs over BLE
	/usr/local/bin/gadget-adelaine list

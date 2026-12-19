CC ?= cc
CFLAGS ?= -O2 -Wall -Wextra -Werror

.PHONY: help test install status wifi bluetooth
help: ## Show utility commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-z_-]+:.*## / {printf "%-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

gadget-pad: gadget-pad.c
	$(CC) $(CFLAGS) -o $@ $<

test: gadget-pad ## Verify controller translation without devices or root
	./gadget-pad --self-test
	python3 -m unittest discover -s . -p 'test_*.py'

install: test ## Install console input and authenticated controller login
	install -m 755 gadget-pad /usr/local/bin/gadget-pad
	install -m 755 gadget gadget-menu gadget-wifi gadget-utility gadget-grafo gadget-adelaine /usr/local/bin/
	install -d /usr/local/lib/gadget
	install -m 644 adelaine_le.py /usr/local/lib/gadget/adelaine_le.py
	install -d /usr/local/libexec
	install -m 755 gadget-tool-window /usr/local/libexec/
	install -d /usr/local/share/gadget
	install -m 644 gadget-pad.c /usr/local/share/gadget/
	install -m 644 gadget-console.sh /etc/profile.d/gadget-console.sh
	install -m 644 gadget-tmux.conf /etc/gadget-tmux.conf
	install -m 644 gadget-pad.service /etc/systemd/system/gadget-pad.service
	install -d /etc/systemd/system/getty@tty1.service.d
	install -m 644 controller-login.conf /etc/systemd/system/getty@tty1.service.d/controller-login.conf
	install -m 644 gadget-console.issue /etc/gadget-console.issue
	install -m 644 gadget-grafo.service gadget-grafo.timer /etc/systemd/system/
	systemctl daemon-reload
	systemctl enable --now gadget-pad.service gadget-grafo.timer

status: ## Show addresses and controller service state
	ip -brief address
	systemctl --no-pager status gadget-pad.service

wifi: ## Scan visible Wi-Fi networks (does not connect or change profiles)
	sudo iw dev wlan0 scan

bluetooth: ## Open the standard Bluetooth management console
	bluetoothctl

menu: ## Open the terminal utility list
	gadget-menu

keyboard: ## Report virtual keyboard availability
	@echo "Terminal-only virtual keyboard is pending; Onboard requires X."

terminal: ## Open a standard shell
	gadget-utility terminal

processes: ## Inspect CPU, memory and running processes
	gadget-utility processes

files: ## Open the stock file manager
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
	sudo -n /usr/local/bin/gadget-adelaine status

PYTHON ?= /home/dylan/.local/share/minnakht-venv/bin/python
DEVICE ?= gadget
.PHONY: help list scan status terminal network hub files keyboard bluetooth grafo logs check
help: ## Show each utility and the script it runs
	@awk 'BEGIN {FS=":.*## "} /^[a-z-]+:.*## / {printf "%-12s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
list: ## Fleet directory — fleet.py list
	$(PYTHON) fleet.py list
scan: ## Scan all advertising fleet terminals over BLE — fleet.py scan
	$(PYTHON) fleet.py scan
status: ## Live radios, USB, addresses and storage — fleet.py status
	$(PYTHON) fleet.py status
terminal: ## Mirror DEVICE's tmux session through BLE — fleet.py term
	$(PYTHON) fleet.py term "$(DEVICE)"
network: ## Same terminal through ordinary network SSH — fleet.py term --transport ssh
	$(PYTHON) fleet.py term "$(DEVICE)" --transport ssh
hub: ## Open the local fleet page in Badwolf
	badwolf http://127.0.0.1:8769/
files: ## Open the stock file manager
	pcmanfm
keyboard: ## Open the stock Onboard keyboard
	onboard
bluetooth: ## Scan/pair any peripheral with the normal BlueZ manager
	blueman-manager
grafo: ## Reconnect the saved Grafo bond — grafo.sh
	sh grafo.sh
logs: ## Show tablet radio, desktop and hub errors
	journalctl -b -u minnakht-connsys -u minnakht-bluetooth-transport -u minnakht-x11 -u minnakht-desktop --no-pager -n 80
check: ## Check scripts and the H4 compatibility changes without hardware
	sh -n start-session.sh load-vendor-module.sh radio-modules.sh startup.sh prepare-session.sh grafo.sh
	$(PYTHON) -m py_compile fleet.py
	$(CC) -O2 -Wall -Wextra -Werror test-h4.c -o /tmp/minnakht-test-h4
	/tmp/minnakht-test-h4

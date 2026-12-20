.DEFAULT_GOAL := help

PYTHON ?= python3
IFACE ?= wlan0
DURATION ?= 30
PACKETS ?= 10000
SNAPLEN ?= 256
FILTER ?=
PROMISC ?= 0
BUSDEV ?=
WINDOW ?= 1 hour ago
FILE ?=
OUT ?=
BASELINE ?=

export IFACE DURATION PACKETS SNAPLEN FILTER PROMISC BUSDEV WINDOW FILE OUT BASELINE

TOOLS := status net firewall ssh-log net-watch wifi wifi-capabilities wifi-scan \
         ble ble-scan ble-events usb usb-detail usb-watch usb-log usb-policy \
         capture review arp-review dns-review baseline check

.PHONY: help $(TOOLS)
help:
	@printf '%s\n' \
	  'Host:     make status | net | firewall | ssh-log | net-watch' \
	  'Wi-Fi:    make wifi | wifi-capabilities | wifi-scan IFACE=wlan0' \
	  'BLE:      make ble | ble-scan DURATION=15 | ble-events DURATION=30' \
	  'USB:      make usb | usb-detail BUSDEV=001:004 | usb-watch | usb-log | usb-policy' \
	  'Packets:  make capture IFACE=wlan0 DURATION=30 FILTER="arp or port 53"' \
	  'Review:   make review | arp-review | dns-review FILE=/path/capture.pcap' \
	  'Compare:  make baseline ; make check' \
	  'See README.md for capture limits, storage paths, and examples.'

$(TOOLS):
	@$(PYTHON) audit.py "$@"

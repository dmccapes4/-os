.PHONY: help lte-start lte-stop lte-status imei sim
help: ## List available modem utilities
	@awk 'BEGIN { FS=":.*## " } /^[a-z-]+:.*## / {printf "%-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
lte-start: ## Start the modem and support services
	systemctl start reef-radio ModemManager
lte-stop: ## Stop the modem to conserve power
	systemctl stop ModemManager reef-radio
lte-status: ## Show modem, SIM and registration state
	/usr/local/sbin/reef-lte-status
imei: ## Read the phone IMEI from the modem
	timeout 10 qmicli -p -d qrtr://0 --dms-get-ids
sim: ## Check SIM presence and PIN state
	timeout 10 qmicli -p -d qrtr://0 --uim-get-card-status

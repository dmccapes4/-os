.DEFAULT_GOAL := help
.PHONY: help phone sms status calls inbox hangup keyboard qwen-chat hotspot hotspot-off hotspot-status hotspot-password
quote = '$(subst ','"'"',$(1))'
ifneq ($(filter phone sms,$(firstword $(MAKECMDGOALS))),)
ifneq ($(words $(MAKECMDGOALS)),2)
$(error Usage: make phone NUMBER or make sms NUMBER)
endif
NUMBER := $(word 2,$(MAKECMDGOALS))
.PHONY: $(NUMBER)
$(NUMBER):
	@:
endif
help: ## Show phone utilities
	@awk 'BEGIN {FS=":.*## "} /^[a-z][a-z-]*:.*## / {printf "%-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
phone: ## make phone NUMBER — place a call
	@/usr/local/bin/reef-phone phone $(call quote,$(NUMBER))
sms: ## make sms NUMBER — type a message, then Enter sends it
	@/usr/local/bin/reef-phone sms $(call quote,$(NUMBER))
status: ## Show modem, registration and SIM state
	@/usr/local/bin/reef-phone status
calls: ## List current calls
	@/usr/local/bin/reef-phone calls
inbox: ## List received/stored SMS messages
	@/usr/local/bin/reef-phone inbox
hangup: ## End current calls
	@/usr/local/bin/reef-phone hangup
keyboard: ## Reconnect the saved Bluetooth keyboard
	@/usr/local/bin/reef-keyboard
qwen-chat: ## Chat with on-device Qwen; no network service
	@/usr/local/bin/reef-qwen-chat
hotspot: ## Start Reef's LTE hotspot
	@/usr/local/bin/reef-hotspot on
hotspot-off: ## Stop the hotspot and turn Wi-Fi off
	@/usr/local/bin/reef-hotspot off
hotspot-status: ## Show hotspot and LTE connection state
	@/usr/local/bin/reef-hotspot status
hotspot-password: ## Show the saved hotspot password
	@/usr/local/bin/reef-hotspot password

PYTHON ?= python3
DEVICE ?= adelaine
.DEFAULT_GOAL := help
.PHONY: help test stage prepare probe activate retire rollback scan terminal status latest thumbnail capture photos
help: ## Show migration operations; stage is offline and never contacts devices
	@awk 'BEGIN {FS=":.*## "} /^[a-z-]+:.*## / {printf "%-12s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
test: ## Test fleet policy, transfers and camera retry behavior without hardware
	$(PYTHON) -m unittest discover -s tests
	$(PYTHON) -m unittest discover -s ../pouch-photos/tests
stage: test ## Build private device bundles; INVENTORY and OUTPUT are required
	$(PYTHON) stage.py --inventory "$(INVENTORY)" --output "$(OUTPUT)"
prepare: ## On target: validate identity, install blessh alongside legacy transport
	$(PYTHON) target.py prepare
probe: ## On Pouch: authenticate Adelaine and read status/catalog over blessh
	$(PYTHON) target.py probe
activate: ## On target: switch applications to blessh after validation
	$(PYTHON) target.py activate
retire: ## On target: remove legacy BLE services after both ends pass transfer tests
	$(PYTHON) target.py retire
rollback: ## On target: restore saved applications/configuration/services
	$(PYTHON) target.py rollback
scan: ## List enrolled fleet candidates over blessh
	fleet scan
terminal: ## Open DEVICE's SSH terminal over blessh
	fleet ssh "$(DEVICE)"
status: ## Read camera status over authenticated BLE SSH
	fleet-photos status
latest: ## Retrieve the latest original JPEG over blessh
	fleet-photos latest
thumbnail: ## Retrieve a small JPEG preview over blessh
	fleet-photos thumbnail
capture: ## Capture once and retrieve its preview over blessh
	fleet-photos capture --thumbnail
photos: ## List stored photo IDs over blessh
	fleet-photos list

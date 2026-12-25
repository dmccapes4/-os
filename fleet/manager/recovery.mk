.PHONY: recover-adelaine recover-pouch
recover-adelaine: ## Open Adelaine's blessh recovery menu
	$(HOME)/.local/bin/gadget-recover adelaine
recover-pouch: ## Open Pouch's blessh recovery menu
	$(HOME)/.local/bin/gadget-recover kangaroo-pouch

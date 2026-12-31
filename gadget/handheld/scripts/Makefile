# Gadget Terminal Script Deck — Adelaine quick commands (Gadget owns control)
#   A setup · B retrieve · X monitor · Y recover
#   Adelaine Radio: Flag → Script Deck → Start (R stays Terminal scroll)

SHELL := /bin/bash
SCRIPTS_DIR := /scripts

# --- Button Bindings ---
BIND_A := adelaine_setup
BIND_B := adelaine_retrieve
BIND_X := adelaine_monitor
BIND_Y := adelaine_recover
BIND_R :=
BIND_L :=

.PHONY: list chmod-scripts btn-A btn-B btn-X btn-Y btn-R btn-L \
	adelaine_setup adelaine_retrieve adelaine_monitor adelaine_recover adelaine_hotspot_test \
	adelaine_radio adelaine_disconnect adelaine_led hello_gadget qwen_chat sync_ggsd

list:
	@printf "A=%s\nB=%s\nX=%s\nY=%s\nR=%s\nL=%s\n" "$(BIND_A)" "$(BIND_B)" "$(BIND_X)" "$(BIND_Y)" "$(BIND_R)" "$(BIND_L)"

chmod-scripts:
	@find "$(SCRIPTS_DIR)" -maxdepth 1 -type f ! -name Makefile ! -name '.*' -exec chmod +x {} +

btn-A: $(BIND_A)
btn-B: $(BIND_B)
btn-X: $(BIND_X)
btn-Y: $(BIND_Y)
btn-R: $(BIND_R)
btn-L: $(BIND_L)

# --- Script Targets ---
adelaine_setup:
	@"$(SCRIPTS_DIR)/adelaine_setup.sh"

adelaine_retrieve:
	@"$(SCRIPTS_DIR)/adelaine_retrieve.sh"

adelaine_monitor:
	@"$(SCRIPTS_DIR)/adelaine_monitor.sh"

adelaine_recover:
	@"$(SCRIPTS_DIR)/adelaine_recover.sh"

adelaine_hotspot_test:
	@"$(SCRIPTS_DIR)/adelaine.sh" hotspot-test

adelaine_radio:
	@"$(SCRIPTS_DIR)/adelaine_radio.sh"

adelaine_disconnect:
	@"$(SCRIPTS_DIR)/adelaine.sh" disconnect

adelaine_led:
	@"$(SCRIPTS_DIR)/adelaine.sh" led

hello_gadget:
	@"$(SCRIPTS_DIR)/hello_gadget.sh"

qwen_chat:
	@"$(SCRIPTS_DIR)/qwen_chat.py"

sync_ggsd:
	@"$(SCRIPTS_DIR)/sync_ggsd.sh"

.PHONY: adelaine_screen
adelaine_screen:
	@"$(SCRIPTS_DIR)/adelaine_screen.sh"

.PHONY: adelaine_grafo
adelaine_grafo:
	@"$(SCRIPTS_DIR)/adelaine_grafo.sh"

.PHONY: adelaine_camera_start
adelaine_camera_start:
	@"$(SCRIPTS_DIR)/adelaine_camera_start.sh"

.PHONY: adelaine_camera_stop
adelaine_camera_stop:
	@"$(SCRIPTS_DIR)/adelaine_camera_stop.sh"

.PHONY: adelaine_interval
adelaine_interval:
	@"$(SCRIPTS_DIR)/adelaine_interval.sh"

# --- Custom Targets ---
# Everything below this marker is preserved by pad/script_makefile.sync_makefile
# when it rewrites /scripts/Makefile. Discovered scripts (kali_*.sh, system_*.sh,
# adelaine_*.sh, fleet_*.sh ...) are added above by the sync; categorization into
# FLEET / KALI / SYSTEM happens in fleet/common/make_targets.py by filename prefix.

.PHONY: categories
categories:
	@python3 /usr/local/lib/fleet/make_targets.py "$(SCRIPTS_DIR)" --categorized

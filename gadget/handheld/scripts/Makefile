# Gadget Terminal Gamepad Script Deck (/scripts/Makefile)
# Button bindings map [A, B, X, Y, R, L] to script make targets below.

SHELL := /bin/bash
SCRIPTS_DIR := /scripts

# --- Button Bindings ---
BIND_A :=
BIND_B := hello_gadget
BIND_X :=
BIND_Y := qwen_chat
BIND_R :=
BIND_L :=

.PHONY: list chmod-scripts btn-A btn-B btn-X btn-Y btn-R btn-L hello_gadget qwen_chat sync_ggsd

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
hello_gadget:
	@"$(SCRIPTS_DIR)/hello_gadget.sh"

qwen_chat:
	@"$(SCRIPTS_DIR)/qwen_chat.py"

sync_ggsd:
	@"$(SCRIPTS_DIR)/sync_ggsd.sh"

# Krotoa Ramble Makefile
# Launch a new offline voice-to-JSON ramble session:
#   make ramble new
#   make ramble new <name>
#   make ramble              (resume latest session)
#   make ramble <reference>  (resume specific session)
#   make ramble list         (list saved ramble JSON vaults)

SHELL := /bin/bash
RAMBLE_BIN ?= /usr/local/bin/krotoa-ramble
TTL ?=

ifeq ($(firstword $(MAKECMDGOALS)),ramble)
  RAMBLE_ARGS := $(wordlist 2,$(words $(MAKECMDGOALS)),$(MAKECMDGOALS))
  RAMBLE_EXTRA_GOALS := $(filter-out ramble,$(sort $(RAMBLE_ARGS)))
  ifneq ($(strip $(RAMBLE_EXTRA_GOALS)),)
    .PHONY: $(RAMBLE_EXTRA_GOALS)
    $(RAMBLE_EXTRA_GOALS):
	@:
  endif
endif

.PHONY: ramble ramble-list help

ramble:
	@RAMBLE_TTL="$(TTL)" "$(RAMBLE_BIN)" $(RAMBLE_ARGS)

ramble-list:
	@"$(RAMBLE_BIN)" list

help:
	@printf "Usage:\n  make ramble new [name]   Start new offline ramble session\n  make ramble [ref]        Resume latest or named session\n  make ramble list         List saved ramble JSON files\n  TTL=45 make ramble new   Start with custom Qwen response TTL (sec)\n"

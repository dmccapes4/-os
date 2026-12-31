# fleet/Makefile — operator entry point for every device in fleet/fleet.json.
#
# All targets are PHONY. They compose two layers:
#   1. action verbs (status, processes, connections, mounts, ping, board)
#   2. host selectors (adelaine, gadget, lucifer, 2nd, hf, ...)
#
# Combined targets: `make <action>-<host>`, e.g.:
#   make status-lucifer      # SSH to lucifer, run remote_status.sh
#   make processes-2nd       # SSH to 2nd (macOS), run remote_processes.sh
#   make board-adelaine      # inline blessh boarding (same as Minnakht does)
#   make ping-all            # ping every host in fleet.json, summarise
#   make status-all          # remote_status.sh on every reachable host
#
# Discovery helpers:
#   make list                # list all known hosts and their current status
#   make reachable           # test ssh connectivity for every host
#   make install-ssh-config  # drop ~/.ssh/config.d/fleet.conf + Include
#
# The scripts under common/scripts/ are shipped TO the remote via `ssh host
# bash -s < script` so no tool has to be installed in advance on the target.

SHELL := /bin/bash

HERE          := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
COMMON_SCRIPT := $(HERE)/common/scripts
SSH           := ssh -o ConnectTimeout=6 -o BatchMode=yes
SSHI          := ssh -o ConnectTimeout=6
PY            := python3

# Hosts with at least an ssh_host entry. Discovered at parse time.
SSH_HOSTS := $(shell $(PY) -c 'import json,sys; d=json.load(open("$(HERE)/fleet.json"))["hosts"]; print(" ".join(sorted(n for n,v in d.items() if v.get("ssh_host"))))')
ALL_HOSTS := $(shell $(PY) -c 'import json; d=json.load(open("$(HERE)/fleet.json"))["hosts"]; print(" ".join(sorted(d)))')

# ---- on-tablet launchers ----------------------------------------------------
# Minnakht's touch console fires every tile as `make <target>`. The APPS row
# runs these; they shell out to swaymsg so the spawned process lands on the
# workspace sway.conf assigns.
#
# All five app targets only make sense on the tablet (they need sway + the app
# binaries). On the workstation they will fail loudly, which is fine — they are
# not the workstation operator's path.

.PHONY: web play code arch perf scan doom

# Args (all optional):
#   WEB_URL=https://... make web
#   PLAY_URL=https://... make play       (empty → mpv with no args)
#   CODE_PATH=/some/dir  make code       (defaults to $HOME)
WEB_URL   ?=
PLAY_URL  ?=
CODE_PATH ?= $(shell echo $$HOME)

web:
	@swaymsg -t command "exec firefox $(WEB_URL)" >/dev/null

play:
	@if [ -z "$(PLAY_URL)" ]; then \
	    swaymsg -t command "exec foot -e mpv" >/dev/null; \
	else \
	    swaymsg -t command "exec foot -e mpv '$(PLAY_URL)'" >/dev/null; \
	fi

code:
	@swaymsg -t command "exec foot -e helix '$(CODE_PATH)'" >/dev/null

arch:
	@swaymsg -t command "exec foot -e ranger '$(CODE_PATH)'" >/dev/null

perf:
	@swaymsg -t command "exec foot -e btop" >/dev/null

# DOOM. Baseline-fun proof the hardware isn't the ceiling. The shareware
# IWAD is kept at /usr/share/doom/doom1.wad (SHA-256
# 1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771, straight
# from Debian non-free).
#   WAD=/path/to/other.wad make doom    to use a different IWAD
WAD ?= /usr/share/doom/doom1.wad

doom:
	@swaymsg -t command "exec env SDL_VIDEODRIVER=wayland doomretro -iwad '$(WAD)' -fullscreen" >/dev/null

# Bluetooth-only scan. Prints each name on its own line as JSON.
scan:
	@blessh scan --format json --timeout 10

# ---- high-level discovery ---------------------------------------------------

.PHONY: help list reachable ping-all status-all install-ssh-config

help:
	@printf 'Fleet orchestrator — the Minnakht console contract.\n\n'
	@printf 'Per-host verbs:   status  processes  connections  mounts  logs  ping  board  exec\n'
	@printf 'Example:          make status-lucifer   make processes-2nd   make board-adelaine\n\n'
	@printf 'On-tablet apps:   web  play  code  arch  perf  scan  doom\n'
	@printf 'Example:          make play PLAY_URL=https://youtu.be/...\n\n'
	@printf 'Discovery:        make list           make reachable        make ping-all   make status-all\n'
	@printf 'Setup:            make install-ssh-config\n\n'
	@printf 'Known hosts (ssh): $(SSH_HOSTS)\n'

list:
	@$(PY) -c 'import json; \
	d=json.load(open("$(HERE)/fleet.json"))["hosts"]; \
	fmt="%-18s %-14s %-18s %-12s %s"; \
	print(fmt % ("NAME","STATUS","SSH_HOST","USER","ROLE")); \
	[print(fmt % (n, v.get("status","?"), v.get("ssh_host","-") or "-", v.get("ssh_user","-") or "-", v.get("role",""))) for n,v in sorted(d.items())]'

install-ssh-config:
	@bash "$(HERE)/common/install_ssh_config.sh"

reachable:
	@for h in $(SSH_HOSTS); do \
	    printf '%-18s ' "$$h"; \
	    if $(SSH) $$h true 2>/dev/null; then echo ok; else echo unreachable; fi; \
	done

ping-all:
	@$(PY) -c 'import json,subprocess; \
	d=json.load(open("$(HERE)/fleet.json"))["hosts"]; \
	[print("%-18s %-16s %s" % (n, v.get("ssh_host","-") or "-", "up" if v.get("ssh_host") and subprocess.run(["ping","-c1","-W1","-n",v["ssh_host"]], capture_output=True).returncode==0 else "down")) for n,v in sorted(d.items())]'

status-all:
	@for h in $(SSH_HOSTS); do \
	    printf '\n################ %s ################\n' "$$h"; \
	    $(SSH) $$h bash -s < $(COMMON_SCRIPT)/remote_status.sh 2>&1 | sed 's/^/  /' | head -40; \
	done

# ---- action verbs × host template ------------------------------------------
# For each known SSH host, define: status-HOST processes-HOST connections-HOST
# mounts-HOST ping-HOST exec-HOST=cmd board-HOST
#
# The common remote_* scripts are streamed into the remote shell via `bash -s`
# so the target never needs the script locally.

define HOST_RULES
.PHONY: status-$(1) processes-$(1) connections-$(1) mounts-$(1) ping-$(1) \
        board-$(1) ssh-$(1) exec-$(1)

status-$(1):
	@$$(SSH) $(1) bash -s < $$(COMMON_SCRIPT)/remote_status.sh

processes-$(1):
	@$$(SSH) $(1) bash -s < $$(COMMON_SCRIPT)/remote_processes.sh

connections-$(1):
	@$$(SSH) $(1) bash -s < $$(COMMON_SCRIPT)/remote_connections.sh

mounts-$(1):
	@$$(SSH) $(1) bash -s < $$(COMMON_SCRIPT)/remote_mounts.sh

ping-$(1):
	@ping -c2 -W2 $$(shell $$(PY) -c 'import json; print(json.load(open("$$(HERE)/fleet.json"))["hosts"]["$(1)"]["ssh_host"])')

ssh-$(1):
	@$$(SSHI) $(1)

exec-$(1):
	@test -n "$$(CMD)" || { echo 'usage: make exec-$(1) CMD="your command"'; exit 2; }
	@$$(SSH) $(1) "$$(CMD)"

board-$(1):
	@radio=$$$$($$(PY) -c 'import json; print(json.load(open("$$(HERE)/fleet.json"))["hosts"]["$(1)"].get("radio_name",""))'); \
	user=$$$$($$(PY) -c 'import json; print(json.load(open("$$(HERE)/fleet.json"))["hosts"]["$(1)"].get("ssh_user",""))'); \
	if [ -z "$$$$radio" ]; then echo "$(1): no BLE radio, falling back to ssh"; exec $$(SSHI) $(1); fi; \
	exec blessh -o HostKeyAlias=fleet-$(1) -o ObscureKeystrokeTiming=no -t $$$${user}@$$$${radio}
endef

$(foreach h,$(SSH_HOSTS),$(eval $(call HOST_RULES,$(h))))

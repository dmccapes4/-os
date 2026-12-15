.RECIPEPREFIX := >
SHELL := /bin/bash
GODOT ?= /opt/godot/godot
PROJECT ?= $(HOME)/dev/solar_system_explorer
.PHONY: run
run:
> @test -x "$(GODOT)" || { echo 'Godot has not been installed yet.' >&2; exit 1; }
> @exec "$(GODOT)" --path "$(PROJECT)" --rendering-method gl_compatibility --display-driver x11 --resolution 720x844 --position 0,0 --max-fps 30

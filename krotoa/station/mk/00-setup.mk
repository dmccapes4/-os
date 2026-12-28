.PHONY: help setup doctor model check-ui console local-qwen test
help:
	@$(STATION) help

setup:
	@$(STATION) setup

doctor: setup
	@$(STATION) doctor

model: setup
	@$(STATION) model

check-ui: setup
	@$(PY) -c 'import gi; gi.require_version("Vte","2.91"); gi.require_version("Gtk","3.0"); from gi.repository import Vte,Gtk'

console: check-ui
	@cd "$(BOOK)" && exec $(PY) console.py

# Optional workstation import only. Inference on the phone uses llama.cpp directly.
local-qwen:
	@$(STATION) import-model

test:
	@cd "$(BOOK)" && $(PY) -m unittest discover -s tests -v

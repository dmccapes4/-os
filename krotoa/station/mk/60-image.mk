# Host-only graph. No target writes a disk, flashes a phone or modifies a live root.
.PHONY: assets engines overlay arch image vm host inspect backup verify-image
verify-image:
	@$(PY) "$(BOOK)arch/verify.py"
inspect:
	@bash "$(BOOK)arch/inspect.sh"
backup:
	@bash "$(BOOK)arch/inspect.sh" backup
host: assets
	@bash "$(BOOK)arch/inputs.sh" host
assets:
	@bash "$(BOOK)arch/inputs.sh" assets
engines:
	@bash "$(BOOK)arch/inputs.sh" engines
overlay: assets engines
	@$(PY) "$(BOOK)arch/stage.py"
arch: overlay
	@bash "$(BOOK)arch/build.sh"
image: arch
	@bash "$(BOOK)arch/image.sh"
vm:
	@bash "$(BOOK)arch/vm.sh"

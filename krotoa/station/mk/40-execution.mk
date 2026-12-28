.PHONY: ask run chat script plan
# 'plan' is also the machine interface, JSON over stdin/stdout.
ask run chat script plan: model
	@$(STATION) $@

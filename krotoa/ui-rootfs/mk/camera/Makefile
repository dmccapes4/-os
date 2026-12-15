.RECIPEPREFIX := >
SHELL := /bin/bash
export PHOTO
.PHONY: capture upload devices
capture:
> @python3 /opt/krotoa-ui/apps/camera.py capture
upload:
> @python3 /opt/krotoa-ui/apps/camera.py upload "$${PHOTO}"
devices:
> @python3 /opt/krotoa-ui/apps/camera.py devices

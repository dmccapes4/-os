.PHONY: help check ssh-check protocol-check request-fastboot screen screen-stop screen-status android-storage
PYTHON ?= ../../.venv/bin/python
USB_PORT ?= 1-2.1.2
help: ## Show the inspectable bootstrap scripts and their purpose
	@printf '%s\n' \
	  'check                Check shell syntax and formatting' \
	  'ssh-check DROPBEAR=  Test the ARM64 server and startup options in QEMU' \
	  'protocol-check       Test the preloader mode request without hardware' \
	  'request-fastboot     Request Fastboot at the next normal USB startup' \
	  'build-bootstrap.sh   Pack static ARM64 tools into init_boot (never flashes)' \
	  'verify-bootstrap.py  Inspect the packed boot header, ramdisk and SSH key' \
	  'prepare-arch.sh      Prepare SD services from the tablet rescue shell' \
	  'startup.sh BINARY    Install the native Linux status screen on Arch' \
	  'screen              Start the native Linux status screen (on tablet)' \
	  'screen-stop         Stop the status screen (on tablet)' \
	  'screen-status       Show screen service output (on tablet)' \
	  'android-storage     Inspect retired Android storage; never erases' \
	  'init                 Native startup: vendor modules, USB and SD mount'

check: ## Check startup scripts without touching a connected device
	sh -n init build-bootstrap.sh prepare-arch.sh onn-bootstrap.conf load-module.sh backup-hardware.sh startup.sh start-screen.sh retire-android.sh
	git diff --check -- .

protocol-check: ## Verify the normal boot-mode protocol on simulated serial ports
	$(PYTHON) test-request-fastboot.py

request-fastboot: ## Wait for this tablet and send the standard Fastboot mode token
	$(PYTHON) -u request-fastboot.py --usb-port "$(USB_PORT)"

ssh-check: ## Exercise the actual ARM64 binary using the existing QEMU builder
	test -f "$(DROPBEAR)"
	docker run --rm --network none --read-only \
	  --tmpfs /tmp:rw,nosuid,nodev,size=32m \
	  --tmpfs /root:rw,nosuid,nodev,mode=0700,size=2m \
	  --env ONN_SSH_TEST_CONTAINER=1 \
	  --mount "type=bind,source=$(abspath $(DROPBEAR)),target=/dropbearmulti,readonly" \
	  --mount "type=bind,source=$(CURDIR),target=/source,readonly" \
	  krotoa-builder:v0.0.1 python3 /source/test-usb-ssh.py

screen: ## Start the small native DRM status screen
	systemctl start onn-linux-screen.service

screen-stop: ## Release the display for another Linux application
	systemctl stop onn-linux-screen.service

screen-status: ## Show display startup errors without hiding output
	systemctl status onn-linux-screen.service --no-pager

android-storage: ## Read-only partition/filesystem inventory on the tablet
	sh retire-android.sh --inspect

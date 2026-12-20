ifeq ($(origin INTERVAL),undefined)
interval: export INTERVAL = 1
capture-interval: export INTERVAL = 60
else
export INTERVAL
endif

.PHONY: capture interval capture-interval sleep-camera wake-camera
capture:
	@/usr/local/sbin/adelaine-device capture

interval capture-interval:
	/usr/local/sbin/adelaine-device camera-interval "$$INTERVAL"
	$(MAKE) wake-camera

sleep-camera:
	systemctl disable --now adelaine-camera.path
	systemctl stop adelaine-camera.service

wake-camera:
	systemctl enable --now adelaine-camera.path

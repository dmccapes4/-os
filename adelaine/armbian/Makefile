.DEFAULT_GOAL := help

project_dir := $(dir $(realpath $(lastword $(MAKEFILE_LIST))))
include $(project_dir)image_capture.mk
include $(project_dir)utils.mk

.PHONY: help
help:
	@printf '%s\n' 'capture       interval' 'capture-interval' 'sleep-camera  wake-camera' \
	    'wifi-scan     wifi-connect' 'wifi-start    wifi-stop' \
	    'ble-scan      ble-connect' 'ble-start     ble-stop' 'ble-advertise-interval' \
	    'ssh-addresses ssh-status' 'ssh-start     ssh-stop' \
	    'screen-off    screen-on' \
	    'radios-off-at-boot' 'disable-radio-sleep-at-boot'

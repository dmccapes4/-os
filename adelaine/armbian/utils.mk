WIFI_DEVICE ?= wlan0
WIFI_PROFILE ?=
BLE_PEER ?=
BLE_INTERVAL_MS ?= 1000
export WIFI_DEVICE WIFI_PROFILE BLE_PEER BLE_INTERVAL_MS

.PHONY: wifi-scan wifi-connect wifi-start wifi-stop ble-scan ble-connect ble-start ble-stop ble-advertise-interval ssh-start ssh-stop ssh-status ssh-addresses
.PHONY: radios-off-at-boot disable-radio-sleep-at-boot
.PHONY: screen-on screen-off
wifi-start:
	rfkill unblock wlan
	if systemctl is-active --quiet NetworkManager; then nmcli radio wifi on; fi

wifi-stop:
	rfkill block wlan

wifi-scan: wifi-start
	if systemctl is-active --quiet NetworkManager; then \
	    nmcli device wifi list ifname "$$WIFI_DEVICE" --rescan yes; \
	else \
	    ip link set dev "$$WIFI_DEVICE" up && iw dev "$$WIFI_DEVICE" scan; \
	fi

wifi-connect: wifi-start
	if systemctl is-active --quiet NetworkManager; then \
	    if [ -n "$$WIFI_PROFILE" ]; then \
	        nmcli connection up id "$$WIFI_PROFILE" ifname "$$WIFI_DEVICE"; \
	    else \
	        nmcli device connect "$$WIFI_DEVICE"; \
	    fi; \
	else \
	    if [ -n "$$WIFI_PROFILE" ]; then \
	        network=$$(wpa_cli -i "$$WIFI_DEVICE" list_networks | \
	            awk -F '\t' '$$1 ~ /^[0-9]+$$/ && $$2 == ENVIRON["WIFI_PROFILE"] { print $$1; exit }'); \
	        [ -n "$$network" ] || { echo 'Saved Wi-Fi profile unavailable' >&2; exit 1; }; \
	        wpa_cli -i "$$WIFI_DEVICE" select_network "$$network" | grep -qx OK; \
	    else \
	        wpa_cli -i "$$WIFI_DEVICE" reconnect | grep -qx OK; \
	    fi; \
	fi

ble-start:
	rfkill unblock bluetooth
	systemctl start bluetooth.service
	bluetoothctl power on

ble-stop:
	rfkill block bluetooth

ble-scan: ble-start
	bluetoothctl --timeout 10 scan le

ble-connect: ble-start
	@if [ -z "$$BLE_PEER" ]; then \
	    set -- $$(bluetoothctl devices Paired | awk '/^Device / {print $$2}'); \
	    [ "$$#" -eq 1 ] || { echo 'Set BLE_PEER to one of the paired addresses' >&2; exit 1; }; \
	    BLE_PEER="$$1"; \
	fi; \
	bluetoothctl devices Paired | awk '/^Device / {print toupper($$2)}' | grep -Fxiq -- "$$BLE_PEER" \
	    || { echo 'BLE_PEER is not paired' >&2; exit 1; }; \
	bluetoothctl --timeout 20 connect "$$BLE_PEER"

ble-advertise-interval: ble-start
	/usr/local/lib/adelaine-armbian/ble-advertise "$$BLE_INTERVAL_MS"

ssh-start ssh-stop ssh-status: ssh-%:
	systemctl $* adelaine-usb-ssh.service

ssh-addresses:
	@ip -brief -4 address show up | awk '\
	    $$2 != "UP" && $$2 != "UNKNOWN" { next } \
	    $$1 == ENVIRON["WIFI_DEVICE"] && $$3 { sub(/\/.*/, "", $$3); print "Wi-Fi " $$3; shown=1 } \
	    $$1 == "usb0" && $$3 { sub(/\/.*/, "", $$3); print "USB " $$3 ":2222"; shown=1 } \
	    END { if (!shown) print "No SSH address" }'

screen-on screen-off:
	@/usr/local/sbin/adelaine-device whisplay-$@

radios-off-at-boot:
	systemctl enable adelaine-radios-off.service

disable-radio-sleep-at-boot:
	systemctl disable adelaine-radios-off.service

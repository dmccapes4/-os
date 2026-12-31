#!/bin/bash
# Bluetooth radio state and paired/known devices.
set -u
command -v bluetoothctl >/dev/null || { echo 'bluez not installed.' >&2; exit 1; }
bluetoothctl show | grep -E 'Powered|Discoverable|Pairable|Name'
echo
bluetoothctl devices Paired  2>/dev/null
echo
bluetoothctl devices Connected 2>/dev/null

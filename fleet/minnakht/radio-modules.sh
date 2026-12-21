#!/bin/sh
# Connsys is shared hardware; neither keyboard nor BLE terminals depend on Wi-Fi.
set -eu
# The retained Android command line points at /vendor/firmware. Arch keeps the
# verified board files here; kernel request_firmware must find WMT_SOC.cfg before
# WMT init. A missing config sends this vendor driver through a crashing cleanup.
firmware=/usr/lib/firmware/onn7core
test -s "$firmware/WMT_SOC.cfg" || { echo 'Missing preserved WMT_SOC.cfg; radio initialization stopped' >&2; exit 1; }
printf '%s' "$firmware" > /sys/module/firmware_class/parameters/path
loader=/usr/local/lib/onn-bootstrap/load-vendor-module.sh
for module in rfkill.ko bluetooth.ko btqca.ko btbcm.ko hci_uart.ko \
    btif_drv.ko conn_md_drv.ko connadp.ko wmt_drv.ko bt_drv_connac1x.ko wmt_chrdev_wifi.ko; do
    "$loader" "$module"
done
/usr/local/libexec/minnakht/busybox mdev -s
/usr/local/libexec/minnakht/radio-init
/usr/local/libexec/minnakht/busybox mdev -s

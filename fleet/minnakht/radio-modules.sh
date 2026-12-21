#!/bin/sh
# Connsys is shared hardware; neither keyboard nor BLE terminals depend on Wi-Fi.
set -eu
loader=/usr/local/lib/onn-bootstrap/load-vendor-module.sh
for module in rfkill.ko bluetooth.ko btqca.ko btbcm.ko hci_uart.ko \
    btif_drv.ko conn_md_drv.ko connadp.ko wmt_drv.ko bt_drv_connac1x.ko wmt_chrdev_wifi.ko; do
    "$loader" "$module"
done
/usr/local/libexec/minnakht/busybox mdev -s
/usr/local/libexec/minnakht/radio-init
/usr/local/libexec/minnakht/busybox mdev -s

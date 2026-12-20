#!/bin/bash
set -euo pipefail

here=$(cd -- "$(dirname -- "$0")" && pwd)
shared=$(dirname -- "$here")
boot=/boot/firmware
config=$boot/config.txt

if [[ $EUID -ne 0 || $# -gt 1 ]]; then
    echo "Usage: sudo $0 [HOST_SSH_PUBLIC_KEY]" >&2
    exit 2
fi
if [[ ! -f /etc/armbian-release ]] ||
    ! tr -d '\0' </proc/device-tree/model | grep -Fq 'Raspberry Pi Zero 2 W'; then
    echo 'Run this on the booted Armbian Pi Zero 2 W.' >&2
    exit 1
fi
if [[ $# -eq 1 ]]; then
    if [[ ! -f $config || ! -f $boot/overlays/dwc2.dtbo ]] || ! mountpoint -q "$boot"; then
        echo 'USB setup needs /boot/firmware mounted with the dwc2 overlay installed.' >&2
        exit 1
    fi
    if ! grep -Eq '^(ssh-|ecdsa-|sk-)' "$1" || ! ssh-keygen -lf "$1" >/dev/null; then
        echo 'Supply a workstation SSH public key file.' >&2
        exit 2
    fi
    modinfo g_ether >/dev/null
fi
if [[ -L /etc/adelaine.conf || ( -f /etc/adelaine.conf &&
    ! -f /opt/adelaine/image_capture.mk && ! -f /etc/ssh/adelaine-usb.conf ) ]]; then
    echo 'An existing Adelaine config was found. Back it up and review it before installing this profile.' >&2
    exit 1
fi

apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core make python3 python3-dbus python3-gi \
    tzdata bluez rfkill iw
if ! command -v uvcdynctrl >/dev/null; then
    echo 'Webcam LED control is optional. Install uvcdynctrl if your camera supports it.'
fi
install -d /opt/adelaine /usr/local/lib/adelaine-armbian /var/lib/adelaine/images
install -m 0644 "$here"/{Makefile,image_capture.mk,utils.mk} /opt/adelaine/
if [[ ! -e /adelaine && ! -L /adelaine ]]; then
    ln -s /opt/adelaine /adelaine
fi
if [[ ! -e /root/Makefile && ! -L /root/Makefile && ! -e /root/makefile && ! -e /root/GNUmakefile ]]; then
    ln -s /opt/adelaine/Makefile /root/Makefile
fi
install -m 0755 "$here/ble-advertise" /usr/local/lib/adelaine-armbian/
install -m 0755 "$shared"/bin/{adelaine-camera-worker,adelaine-camera-device,adelaine-device,adelaine-led} /usr/local/sbin/
install -m 0644 "$shared"/systemd/adelaine-camera.{service,path} /etc/systemd/system/
install -m 0644 "$here/adelaine-radios-off.service" /etc/systemd/system/
install -m 0644 "$here/90-adelaine-camera.rules" /etc/udev/rules.d/
[[ -e /etc/adelaine.conf ]] || install -m 0644 "$here/adelaine.conf" /etc/adelaine.conf
udevadm control --reload
udevadm trigger --subsystem-match=video4linux --action=add
udevadm settle
systemctl daemon-reload
systemctl enable --now adelaine-camera.path
if [[ $# -eq 0 ]]; then
    echo 'Capture installed. Run make -C /opt/adelaine help to list device commands.'
    exit 0
fi

apt-get install -y --no-install-recommends iproute2 openssh-server rsync
install -m 0755 "$here/usb-link" /usr/local/lib/adelaine-armbian/
install -m 0644 "$here/adelaine-usb-ssh.service" /etc/systemd/system/
install -m 0644 "$here/adelaine-usb-modprobe.conf" /etc/modprobe.d/
install -m 0644 "$here/adelaine-usb.conf" /etc/ssh/
install -m 0600 "$1" /etc/ssh/adelaine-usb-authorized-keys

include='include adelaine-otg.txt'
printf '%s\n' 'dtoverlay=dwc2,dr_mode=otg' > "$boot/adelaine-otg.txt"
if ! grep -Fxq "$include" "$config"; then
    [[ -e $config.pre-adelaine ]] || cp -- "$config" "$config.pre-adelaine"
    printf '\n[all]\n%s\n' "$include" >>"$config"
fi
systemctl daemon-reload
systemctl enable adelaine-usb-ssh.service
printf '%s\n' 'Capture and USB management installed. Reboot to activate USB management.' \
    'Record the USB SSH host key fingerprint before reboot:'
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub

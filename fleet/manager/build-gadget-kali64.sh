#!/bin/bash
# Run on a disposable Kali build machine, not on the SD or a live fleet device.
# This prepares a custom image; it never writes a physical disk.
set -euo pipefail
build_dir=${1:?Usage: build-gadget-kali64.sh /absolute/path/to/new-build-directory [--build]}
[[ "$build_dir" = /* ]] || { echo 'Use an absolute build directory' >&2; exit 2; }
[[ ! -e "$build_dir" ]] || { echo 'Build directory must not already exist' >&2; exit 2; }
commit=af5bfb63f242348e577492b16aa9816e7dc8a766
git clone https://gitlab.com/kalilinux/build-scripts/kali-arm.git "$build_dir"
git -C "$build_dir" checkout --detach "$commit"
python3 - "$build_dir" <<'PY'
from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/'raspberry-pi-zero-2-w.sh';s=p.read_text()
old='linux-image-rpi-v7 linux-image-rpi-v7l linux-headers-rpi-v7 linux-headers-rpi-v7l'
if s.count(old)!=1:raise SystemExit('Unexpected upstream kernel recipe; no adaptation applied')
s=s.replace(old,'linux-image-rpi-v8 linux-headers-rpi-v8')
s=s.replace('architecture=${architecture:-"armhf"}','architecture=${architecture:-"arm64"}')
s=s.replace('desktop=${desktop:-"xfce"}','desktop=${desktop:-"none"}')
p.write_text(s)
# Upstream desktop=none selects a minimal package list. Add the security tools
# explicitly so this stays Kali headless, rather than only a minimal base.
p=root/'common.d/packages.sh'
with p.open('a') as f:f.write('\npackages="$packages kali-linux-headless alsa-utils bluez openssh-server python3-venv dialog tmux build-essential"\n')
p=root/'common.d/rpi_firmware.sh'
with p.open('a') as f:
    f.write('''
# Gadget ARM64 / GPi configuration. Preserve the image's new root PARTUUID.
cat <<'GADGET_CONFIG' >> "${work_dir}/boot/firmware/config.txt"
[all]
arm_64bit=1
auto_initramfs=1
dtoverlay=vc4-kms-v3d,nohdmi
max_framebuffers=1
disable_fw_kms_setup=1
dtoverlay=dwc2,dr_mode=host
enable_tvout=0
dtoverlay=vc4-kms-dpi-generic,hactive=640,hfp=20,hsync=2,hbp=20
dtparam=vactive=480,vfp=1,vsync=1,vbp=2,rgb666-padhi
dtparam=clock-frequency=19200000
dtparam=width-mm=60,height-mm=45
dtoverlay=audremap,pins_18_19,swap_lr
gpio=27=op,dh
dtoverlay=gpio-shutdown,gpio_pin=26
dtoverlay=gpio-poweroff,gpiopin=27,active_low=1
GADGET_CONFIG
''')
PY
git -C "$build_dir" diff --stat
if [[ ${2:-} != --build ]]; then
    echo 'Recipe prepared only. Review the diff, install upstream build dependencies on Kali,'
    echo 'then run as root from that directory: architecture=arm64 desktop=none ./raspberry-pi-zero-2-w.sh --arch arm64'
    echo 'This custom image is not boot-qualified. Do not describe it as an official Zero 2 W ARM64 release.'
    exit 0
fi
[[ "$(id -u)" -eq 0 ]] || { echo '--build requires root on the disposable Kali build machine' >&2; exit 2; }
source /etc/os-release
[[ "$ID" = kali ]] || { echo 'Upstream supports building on Kali; use a Kali build machine' >&2; exit 2; }
cd "$build_dir"
# Operator explicitly selected --build: these upstream steps install build
# dependencies and create loop-backed image files. No SD path is accepted.
./common.d/build_deps.sh
architecture=arm64 desktop=none ./raspberry-pi-zero-2-w.sh --arch arm64

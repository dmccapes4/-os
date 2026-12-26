#!/bin/bash
# Boot the Minnakht image in QEMU on the tablet's kernel version. No sudo.
#   ./run.sh             serial console here; Ctrl-A X quits
#   ./run.sh -display gtk ...   extra arguments go to QEMU
# SSH is forwarded to 127.0.0.1:2222. Changes are discarded unless KEEP=1.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
build=$here/_build
image=${IMAGE:-$here/../image/_build/root.img}
tar=$here/../image/_build/minnakht.tar
mkdir -p "$build"

# Google's certified build of the same 6.6.102 kernel family the tablet runs.
GKI=gki-certified-boot-android15-6.6-2025-10_r1
if [ ! -f "$build/Image" ]; then
    curl -fsS -o "$build/$GKI.zip" "https://dl.google.com/android/gki/$GKI.zip"
    python3 - "$build" "$GKI" <<'PY'
import struct, sys, zipfile
from pathlib import Path
build, name = Path(sys.argv[1]), sys.argv[2]
with zipfile.ZipFile(build / (name + '.zip')) as z:
    boot = z.read(next(n for n in z.namelist() if n.endswith('boot-6.6.img')))
assert boot[:8] == b'ANDROID!' and struct.unpack('<I', boot[40:44])[0] == 4
size = struct.unpack('<I', boot[8:12])[0]
kernel = boot[4096:4096 + size]          # header v4: one 4 KiB header page
assert kernel[56:60] == b'ARMd'
(build / 'Image').write_bytes(kernel)
PY
fi

# Drivers from the same build: virtual display, input, network, Bluetooth, Wi-Fi.
CI=https://ci.android.com/builds/submitted/14202157/kernel_virt_aarch64/latest/raw
[ -f "$build/drivers.img" ] || curl -fsSL -o "$build/drivers.img" "$CI/initramfs.img"
# The kernel refuses its own core modules unless they are Google's signed copies.
[ -f "$build/signed.tar.gz" ] || curl -fsSL -o "$build/signed.tar.gz" \
    "${CI/kernel_virt_aarch64/kernel_aarch64}/system_dlkm_staging_archive.tar.gz"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/bin"
tar -C "$work" --strip-components=3 -xf "$tar" ./usr/bin/busybox
mv "$work/busybox" "$work/bin/busybox"
(cd "$work" && lz4 -dcq "$build/drivers.img" | cpio -idm --quiet 'lib/modules/*')
tar -C "$work" -xzf "$build/signed.tar.gz" --wildcards '*/kernel/*.ko'
install -m 755 "$here/init" "$work/init"
(cd "$work" && find . | cpio --quiet -o -H newc -R 0:0) | gzip -1 > "$build/initramfs.gz"

# A throwaway key for this VM only, handed over as a systemd credential.
[ -f "$build/key" ] || ssh-keygen -q -t ed25519 -N '' -C minnakht-vm -f "$build/key"
key=$(base64 -w0 < "$build/key.pub")

snapshot=on
[ "${KEEP:-0}" = 0 ] || snapshot=off
# AIR=n joins n Bluetooth adapters to the shared virtual radio (_build/air -s). They
# arrive as serial lines carrying HCI, which is how the tablet's radio arrives.
air=()
APPEND=${APPEND:-}
[ "${AIR:-0}" = 0 ] || air=(-device virtio-serial-pci); APPEND+=" systemd.mask=serial-getty@hvc0.service"
for ((n = 1; n <= ${AIR:-0}; n++)); do
    air+=(-chardev "socket,id=air$n,path=/tmp/bt-server-bredrle" -device "virtconsole,chardev=air$n")
done

# The login credentials apply to this VM's serial console only.
qemu-system-aarch64 -M virt -cpu cortex-a76 -smp 8 -m 4096 \
    -kernel "$build/Image" -initrd "$build/initramfs.gz" \
    -append "console=ttyAMA0 minnakht.vm rdinit=/init loglevel=5 systemd.show_status=1 systemd.set_credential=agetty.autologin:root systemd.set_credential=login.noauth:yes systemd.set_credential_binary=ssh.authorized_keys.root:$key ${APPEND:-}" \
    -device qemu-xhci \
    -drive "if=none,id=root,format=raw,file=$image,snapshot=$snapshot" -device usb-storage,drive=root \
    -netdev user,id=n0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=n0,romfile= \
    -device virtio-gpu-pci,xres=600,yres=1024 -device virtio-keyboard-pci -device virtio-tablet-pci \
    "${air[@]}" \
    -qmp "unix:$build/qmp.sock,server,nowait" \
    -display none -serial mon:stdio "$@"

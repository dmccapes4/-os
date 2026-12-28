#!/bin/bash
# Boot a throwaway VM, never the phone. Public GKI and virtio module cache only.
set -euo pipefail
cd "$(dirname "$0")"
vm=${VM_CACHE:-"$PWD/../../../fleet/minnakht/vm/_build"}
arch="$PWD/../../build/station/arch"
test -f "$vm/Image" && test -f "$vm/initramfs.gz" || {
    echo "Need the fleet GKI Image and virtio initramfs.gz cache (VM_CACHE)." >&2; exit 1; }
work=$(mktemp -d)
trap 'test ! -d "$work" || python3 -c "import shutil,sys;shutil.rmtree(sys.argv[1])" "$work"' EXIT
(cd "$work" && zcat "$vm/initramfs.gz" | cpio -id --quiet 'bin/busybox' 'lib/modules/*')
install -m755 vm-init "$work/init"
(cd "$work" && find . -print0 | cpio --quiet -0 -o --format=newc | gzip -1) > "$arch/initramfs.gz"
# The serial auto-login is only an ephemeral QEMU command-line credential.
qemu-system-aarch64 -M virt -cpu cortex-a76 -smp 6 -m 4096 -nic none \
    -kernel "$vm/Image" -initrd "$arch/initramfs.gz" \
    -append "console=ttyAMA0 rdinit=/init loglevel=4 systemd.show_status=1 systemd.set_credential=agetty.autologin:root systemd.set_credential=login.noauth:yes" \
    -device qemu-xhci -drive "if=none,id=root,format=raw,file=$arch/krotoa-arch.ext4,snapshot=on" \
    -device usb-storage,drive=root -device virtio-gpu-pci,xres=720,yres=1600 \
    -device virtio-keyboard-pci -device virtio-tablet-pci \
    -qmp "unix:$arch/qmp.sock,server,nowait" -display none -serial mon:stdio

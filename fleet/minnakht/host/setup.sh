#!/bin/bash
# Install the build and emulation tools. Run on the workstation:  sudo ./setup.sh
# Installs Ubuntu packages only and touches no removable devices. The packages do
# enable services (qemu-kvm, pesign, foot-server for the user) and rebuild the
# host initramfs. After uidmap was installed, Cursor's command sandbox stopped
# starting on heuristic-friction.
set -euo pipefail
test "$(id -u)" = 0 || { echo 'Run with sudo.' >&2; exit 1; }

apt-get update
apt-get install -y --no-install-recommends \
    qemu-system-arm qemu-user-binfmt qemu-utils \
    mkosi uidmap pacman-package-manager makepkg systemd-container \
    gcc-aarch64-linux-gnu libc6-dev-arm64-cross libc6-armhf-cross \
    lz4 zstd foot sway bluez-test-tools

echo
for tool in qemu-system-aarch64 qemu-aarch64 qemu-arm mkosi pacman newuidmap \
            aarch64-linux-gnu-gcc lz4 foot sway btvirt; do
    printf '%-24s %s\n' "$tool" "$(command -v "$tool" || echo MISSING)"
done
echo 'If only btvirt is MISSING, it will be built from BlueZ source instead.'

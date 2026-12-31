#!/bin/bash
# Build Minnakht's root filesystem. No sudo.
#   ./build.sh          -> _build/minnakht.tar and _build/root.img
set -euo pipefail
cd "$(dirname "$0")"

# The boot shim on the tablet finds its root by this filesystem UUID.
ROOT_UUID=c6afddb7-e46b-469f-8010-e00db8aa4c8e
SIZE=${SIZE:-6G}    # fits the 8 GB development card

# pacman 7.1 refuses to start unless its cache directory already exists.
mkdir -p _build/incremental/arch~rolling~arm64~main.metadata.cache/cache/pacman/pkg \
         _build/cache/cache/pacman/pkg
args=()
if [ ! -d /usr/share/makepkg ]; then
    # pacman-key needs this library; host/setup.sh now installs it.
    test -d _build/makepkg-tree/usr/share/makepkg || {
        echo 'Install the makepkg package first (see host/setup.sh).' >&2; exit 1; }
    args+=("--sandbox-tree=$PWD/_build/makepkg-tree")
fi

# Upstream's own blessh package, unmodified, at the version the whole fleet pins.
read -r blessh sum < <(python3 -c '
import json
asset = json.load(open("../../blessh/upstream.json"))
print(asset["assets"]["arm64"]["file"], asset["assets"]["arm64"]["sha256"], asset["tag"])' |
    while read -r file sum tag; do
        [ -f "_build/$file" ] || curl -fsSL -o "_build/$file" "https://github.com/lomalkin/blessh/releases/download/$tag/$file"
        echo "$file $sum"
    done)
echo "$sum  _build/$blessh" | sha256sum -c --quiet
rm -rf _build/blessh-tree
dpkg-deb -x "_build/$blessh" _build/blessh-tree

# The tablet's own drivers, firmware and radio tools, from the card backup.
hardware=${HARDWARE:-$(ls -d ~/dev/device-backups/minnakht-card-*/hardware-files.tar.zst | tail -1)}
(cd "$(dirname "$hardware")" && grep hardware-files SHA256SUMS | sha256sum -c --quiet)
rm -rf _build/hw-tree
mkdir _build/hw-tree
# The 7.x modules belong to Arch's generic kernel, which the tablet never runs.
# Without its firmware file the touch driver can never reflash the touch chip.
tar -C _build/hw-tree --exclude='usr/lib/modules/7.*' --exclude='*/JD9365TL_*.bin' --exclude='*/minnakht/busybox' -xf "$hardware"
install -m 755 ../hw/{radio-modules,load-vendor-module}.sh _build/hw-tree/usr/local/libexec/minnakht/
# Built from source: the backup's copy quits when the radio's queue fills up.
aarch64-linux-gnu-gcc -O2 -Wall -Wextra -Werror -static \
    -o _build/hw-tree/usr/local/libexec/minnakht/stp-hci-bridge ../hw/stp-hci-bridge.c

mkosi --force "${args[@]}" build

rm -f _build/root.img
truncate -s "$SIZE" _build/root.img
# mke2fs reads ownership straight from the tar, so this needs no root either.
mke2fs -q -t ext4 -L minnakht -U "$ROOT_UUID" -d _build/minnakht.tar _build/root.img
e2fsck -fn _build/root.img
ls -lhs _build/minnakht.tar _build/root.img

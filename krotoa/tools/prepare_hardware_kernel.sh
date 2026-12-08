#!/bin/sh
# Run only in the pinned builder, with this workspace mounted at /work.
set -eu
test -f /.dockerenv
cd /work/build/linux-hardware
test "$(git rev-parse HEAD)" = c545b9e890d723b5dd0beb6a7a067a0e16088e65
test -z "$(git status --porcelain)"
out=/work/build/kernel-hardware
test ! -e "$out"
mkdir "$out"
cp /work/artifacts/reference/kernel.config "$out/.config"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=+
export KBUILD_BUILD_USER=krotoa KBUILD_BUILD_HOST=krotoa-builder KBUILD_BUILD_VERSION=1
make O="$out" olddefconfig
test "$(make -s O="$out" kernelrelease)" = 7.3.0-rc4-kangaroo-fogona+
make O="$out" -j4 vmlinux

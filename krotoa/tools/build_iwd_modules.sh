#!/bin/sh
# Use the existing pinned ARM64 toolchain and prepared recovered-kernel ABI.
set -eu
test -f /.dockerenv
src=/work/build/linux-hardware
out=/work/build/kernel-hardware
modules=/work/build/krotoa-iwd-modules
test "$(git -C "$src" rev-parse HEAD)" = c545b9e890d723b5dd0beb6a7a067a0e16088e65
test -z "$(git -C "$src" status --porcelain)"
test -s "$out/vmlinux.symvers"
mkdir -p "$modules"
# Build AF_ALG alongside its interfaces to provide their modpost exports.
# The installed in-tree af_alg is retained; it comes from this same source.
cp "$src/crypto/af_alg.c" "$src/crypto/algif_hash.c" "$src/crypto/algif_skcipher.c" "$modules/"
printf 'obj-m += af_alg.o algif_hash.o algif_skcipher.o\n' >"$modules/Kbuild"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=+
export KBUILD_BUILD_USER=krotoa KBUILD_BUILD_HOST=krotoa-builder KBUILD_BUILD_VERSION=1
test "$(make -s -C "$src" O="$out" kernelrelease)" = 7.3.0-rc4-kangaroo-fogona+
make -C "$src" O="$out" M="$modules" -j4 modules

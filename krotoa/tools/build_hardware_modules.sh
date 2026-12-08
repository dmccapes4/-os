#!/bin/sh
# Build inside the pinned toolchain; only /work is writable project storage.
set -eu
test -f /.dockerenv
src=/work/build/linux-hardware
out=/work/build/kernel-hardware
modules=/work/build/krotoa-hardware-modules
test "$(git -C "$src" rev-parse HEAD)" = c545b9e890d723b5dd0beb6a7a067a0e16088e65
test -z "$(git -C "$src" status --porcelain)"
test -s "$out/vmlinux.symvers"
mkdir -p "$modules"
cp /work/tools/hardware/cw2217_readonly.c /work/tools/hardware/charging_policy.h /work/tools/hardware/Kbuild "$modules/"
python3 /work/tools/hardware/patch_charger.py "$src/drivers/power/supply/bq25890_charger.c" "$modules/bq25890_charger.c"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=+
export KBUILD_BUILD_USER=krotoa KBUILD_BUILD_HOST=krotoa-builder KBUILD_BUILD_VERSION=1
test "$(make -s -C "$src" O="$out" kernelrelease)" = 7.3.0-rc4-kangaroo-fogona+
make -C "$src" O="$out" modules_prepare
# The vmlinux-only preparation has all built-in exports. The two modules use
# no other module exports; missing symbols remain fatal in modpost.
cp "$out/vmlinux.symvers" "$out/Module.symvers"
make -C "$src" O="$out" M="$modules" -j4 modules
aarch64-linux-gnu-gcc -O2 -Wall -Wextra -Werror -static /work/tools/hardware/read_charger.c -o "$modules/read-charger"
python3 /work/tools/hardware/test_charger_bus.py
cc -std=c11 -O2 -Wall -Wextra -Werror /work/tools/hardware/test_policy.c -o "$modules/test-policy"
"$modules/test-policy"

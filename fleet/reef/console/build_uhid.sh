#!/bin/bash
# Build the missing stock UHID driver against Reef's existing matching headers.
# Does not install modules or modify a device or kernel tree.
set -euo pipefail
repo=$(cd -- "$(dirname -- "$0")/../../.." && pwd)
config=${1:?Usage: build_uhid.sh RUNNING_KERNEL_CONFIG OUTPUT_DIRECTORY}
dest=${2:?Usage: build_uhid.sh RUNNING_KERNEL_CONFIG OUTPUT_DIRECTORY}
config=$(realpath "$config")
mkdir -p "$dest"
dest=$(realpath "$dest")
source_dir=$repo/krotoa/build/linux-hardware
build_dir=$repo/krotoa/build/kernel-hardware
test "$(git -C "$source_dir" rev-parse HEAD)" = c545b9e890d723b5dd0beb6a7a067a0e16088e65
test -z "$(git -C "$source_dir" status --porcelain)"
grep -Fx '#define UTS_RELEASE "7.3.0-rc4-kangaroo-fogona+"' "$build_dir/include/generated/utsrelease.h"
# This compiler capability differs between the recorded and prepared configs;
# every actual kernel feature must match before using these generated headers.
diff -u <(sed '/^CONFIG_CC_CAN_LINK=y$/d' "$config") \
        <(sed '/^CONFIG_CC_CAN_LINK=y$/d' "$build_dir/.config")
cp "$source_dir/drivers/hid/uhid.c" "$dest/uhid.c"
printf 'obj-m := uhid.o\n' >"$dest/Makefile"
docker run --rm -v "$repo/krotoa:/work:ro" -v "$dest:/module" \
    kangaroo-linux-recovery-toolchain:20261206 \
    make -C /work/build/linux-hardware O=/work/build/kernel-hardware \
    ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- M=/module modules
modinfo "$dest/uhid.ko"
sha256sum "$dest/uhid.ko" "$config" "$build_dir/Module.symvers"

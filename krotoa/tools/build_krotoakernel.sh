#!/usr/bin/env bash
# Build clean 0.0.1-krotoakernel + full module tree + Krotoa CW2217/SC89890H drivers.
# Run inside krotoa-builder:v0.0.1 with /home/dylanmccapes/dev/kyrios-os/krotoa mounted at /work.
set -euo pipefail

test -f /.dockerenv
git config --global --add safe.directory '*'
SRC="/work/build/linux-hardware"
RELEASE="0.0.1-krotoakernel"
BUILD="/work/build/obj-${RELEASE}"
EXTMOD="/work/build/extmod-${RELEASE}"
OUT="/work/artifacts/krotoakernel-0.0.1"

test "$(git -C "$SRC" rev-parse HEAD)" = "c545b9e890d723b5dd0beb6a7a067a0e16088e65"
test -z "$(git -C "$SRC" status --porcelain)"

rm -rf "$BUILD" "$EXTMOD" "$OUT"
mkdir -p "$BUILD" "$EXTMOD" "$OUT/dtbs" "$OUT/rootfs"

cp /work/artifacts/reference/kernel.config "$BUILD/.config"

"$SRC/scripts/config" --file "$BUILD/.config" \
  --set-str LOCALVERSION "-krotoakernel" \
  --disable LOCALVERSION_AUTO \
  --set-str DEFAULT_HOSTNAME "krotoa" \
  --enable BT_LE \
  --enable BT_LE_L2CAP_ECRED \
  --enable BT_LEDS \
  --enable BT_MSFTEXT \
  --enable BT_AOSPEXT \
  --enable BT_DEBUGFS \
  --module BT_RFCOMM \
  --enable BT_RFCOMM_TTY \
  --module BT_BNEP \
  --enable BT_BNEP_MC_FILTER \
  --enable BT_BNEP_PROTO_FILTER \
  --module BT_6LOWPAN \
  --module BT_HCIVHCI \
  --module BT_VIRTIO \
  --enable UHID \
  --enable HID_BATTERY_STRENGTH \
  --enable INPUT_UINPUT \
  --enable VIRTIO_INPUT \
  --module CRYPTO_USER_API_HASH \
  --module CRYPTO_USER_API_SKCIPHER \
  --module CRYPTO_USER_API_AEAD

export ARCH=arm64
export CROSS_COMPILE=aarch64-linux-gnu-
export KBUILD_BUILD_USER=krotoa
export KBUILD_BUILD_HOST=krotoa-builder
export KBUILD_BUILD_VERSION=1

JOBS="$(nproc)"
echo "[1/5] Resolving Kconfig for ${RELEASE} (jobs=${JOBS})..."
make -C "$SRC" O="$BUILD" KERNELRELEASE="$RELEASE" olddefconfig

GOT_REL="$(make -s -C "$SRC" O="$BUILD" KERNELRELEASE="$RELEASE" kernelrelease)"
test "$GOT_REL" = "$RELEASE"

for sym in \
  "CONFIG_BT_LE=y" \
  "CONFIG_BT_LE_L2CAP_ECRED=y" \
  "CONFIG_BT_RFCOMM=m" \
  "CONFIG_BT_BNEP=m" \
  "CONFIG_BT_DEBUGFS=y" \
  "CONFIG_BT_HCIVHCI=m" \
  "CONFIG_UHID=y" \
  "CONFIG_HID_BATTERY_STRENGTH=y" \
  "CONFIG_INPUT_UINPUT=y" \
  "CONFIG_QCOM_FASTRPC=m" \
  "CONFIG_CRYPTO_USER_API_HASH=m" \
  "CONFIG_CRYPTO_USER_API_SKCIPHER=m" \
  "CONFIG_VIRTIO_BLK=y" \
  "CONFIG_VIRTIO_NET=y" \
  "CONFIG_SERIAL_AMBA_PL011=y" \
  "CONFIG_EXT4_FS=y"
do
  grep -qx "$sym" "$BUILD/.config" || { echo "Missing required symbol: $sym" >&2; exit 1; }
done
! grep -qi "kangaroo" "$BUILD/.config" || { echo "Found unwanted kangaroo string in .config!" >&2; exit 1; }

echo "[2/5] Building Image, Image.gz, modules, and dtbs for ${RELEASE}..."
make -C "$SRC" O="$BUILD" KERNELRELEASE="$RELEASE" -j"$JOBS" Image Image.gz modules dtbs

echo "[3/5] Building & testing Krotoa CW2217 + SC89890H charging modules..."
cp /work/tools/hardware/cw2217_readonly.c /work/tools/hardware/charging_policy.h /work/tools/hardware/Kbuild "$EXTMOD/"
python3 /work/tools/hardware/patch_charger.py "$SRC/drivers/power/supply/bq25890_charger.c" "$EXTMOD/bq25890_charger.c"
make -C "$SRC" O="$BUILD" KERNELRELEASE="$RELEASE" M="$EXTMOD" -j"$JOBS" modules
aarch64-linux-gnu-gcc -O2 -Wall -Wextra -Werror -static /work/tools/hardware/read_charger.c -o "$OUT/read-charger"
python3 /work/tools/hardware/test_charger_bus.py
cc -std=c11 -O2 -Wall -Wextra -Werror /work/tools/hardware/test_policy.c -o "$EXTMOD/test-policy"
"$EXTMOD/test-policy"

echo "[4/5] Installing modules and running depmod for ${RELEASE}..."
make -C "$SRC" O="$BUILD" KERNELRELEASE="$RELEASE" INSTALL_MOD_PATH="$OUT/rootfs" INSTALL_MOD_STRIP=1 modules_install
mkdir -p "$OUT/rootfs/lib/modules/${RELEASE}/updates/krotoa"
cp "$EXTMOD/cw2217_readonly.ko" "$EXTMOD/krotoa_charger.ko" "$OUT/rootfs/lib/modules/${RELEASE}/updates/krotoa/"
aarch64-linux-gnu-strip --strip-debug "$OUT/rootfs/lib/modules/${RELEASE}/updates/krotoa/"*.ko
rm -f "$OUT/rootfs/lib/modules/${RELEASE}/build" "$OUT/rootfs/lib/modules/${RELEASE}/source"
depmod -b "$OUT/rootfs" -F "$BUILD/System.map" "$RELEASE"

echo "[5/5] Packaging kernel, DTBs, and SHA256SUMS..."
cp "$BUILD/arch/arm64/boot/Image" "$OUT/Image"
gzip -9 -n -c "$BUILD/arch/arm64/boot/Image" > "$OUT/vmlinuz.gz"
cp "$BUILD/.config" "$OUT/kernel.config"
cp "$BUILD/System.map" "$OUT/System.map"
cp /work/artifacts/board-20261208-hardware-r2/sm6225-motorola-fogona-krotoa.dtb "$OUT/dtbs/sm6225-motorola-fogona-krotoa.dtb"
cp /work/artifacts/board-20261208-hardware-r2/sm6225-motorola-fogona-krotoa.dtb "$OUT/dtbs/sm6225-motorola-fogona-icnl9916c.dtb"

# Verify ARM64 Image header and embedded UTS_RELEASE string
python3 - <<'PY'
import gzip, pathlib
out = pathlib.Path("/work/artifacts/krotoakernel-0.0.1")
raw = gzip.decompress((out / "vmlinuz.gz").read_bytes())
assert raw[0x38:0x3c] == b"ARM\x64", "Invalid ARM64 Image magic"
assert b"0.0.1-krotoakernel\x00" in raw, "Missing 0.0.1-krotoakernel UTS_RELEASE in Image"
assert b"kangaroo-fogona" not in raw.lower(), "Found unwanted kangaroo-fogona string in compiled kernel Image!"
assert b"7.3.0-rc4" not in raw, "Found unwanted 7.3.0-rc4 release string in compiled kernel Image!"
print(f"Verified ARM64 Image ({len(raw):,} bytes) -> UTS_RELEASE=0.0.1-krotoakernel, clean identity")
PY

(cd "$OUT" && sha256sum Image vmlinuz.gz kernel.config System.map read-charger dtbs/*.dtb > SHA256SUMS)
chown -R "${HOST_UID:-1000}:${HOST_GID:-1000}" "$OUT" "$BUILD" "$EXTMOD"
echo "SUCCESS: ${RELEASE} built in ${OUT}"

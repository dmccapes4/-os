#!/bin/bash
set -euo pipefail
test -f /.dockerenv
cd /work/build/u-boot
test "$(git rev-parse HEAD)" = 99097812a028c5fd47cf76326b091e0123f603c1
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
export KBUILD_BUILD_USER=krotoa KBUILD_BUILD_HOST=krotoa-builder KBUILD_BUILD_VERSION=1
export SOURCE_DATE_EPOCH=1796601600
OUT=/work/build/uboot-maintenance
mkdir -p "$OUT" /work/artifacts/maintenance /work/evidence/maintenance-build
cp /work/config/maintenance.env board/qualcomm/krotoa-maintenance.env
# Regenerate the one modified source from its pinned original on every build.
git show HEAD:dts/upstream/src/arm64/qcom/sm6225-motorola-fogona.dts > dts/upstream/src/arm64/qcom/sm6225-motorola-fogona.dts
cat /work/config/uboot-usb.dtsi >> dts/upstream/src/arm64/qcom/sm6225-motorola-fogona.dts
cp /work/artifacts/reference/uboot.config "$OUT/.config"
scripts/config --file "$OUT/.config" \
    --set-str ENV_DEFAULT_ENV_TEXT_FILE board/qualcomm/krotoa-maintenance.env \
    --set-str LOCALVERSION -krotoa-maintenance \
    --disable LOCALVERSION_AUTO --disable FASTBOOT_FLASH \
    --disable TOOLS_MKEFICAPSULE --enable CMD_XIMG --enable CMD_BOOTI \
    --set-val SYS_XIMG_LEN 0x8000000
make O="$OUT" olddefconfig
grep -qx 'CONFIG_ENV_DEFAULT_ENV_TEXT_FILE="board/qualcomm/krotoa-maintenance.env"' "$OUT/.config"
grep -qx '# CONFIG_FASTBOOT_FLASH is not set' "$OUT/.config"
for required in CONFIG_FIT CONFIG_SHA256 CONFIG_CMD_XIMG CONFIG_CMD_BOOTI CONFIG_USB_FUNCTION_FASTBOOT CONFIG_USB_FUNCTION_ACM; do
    grep -qx "$required=y" "$OUT/.config"
done
make O="$OUT" -j4
cp "$OUT/.config" /work/artifacts/maintenance/uboot.config
git diff -- dts/upstream/src/arm64/qcom/sm6225-motorola-fogona.dts > /work/evidence/maintenance-build/usb-source.patch
python3 /work/tools/package_maintenance.py

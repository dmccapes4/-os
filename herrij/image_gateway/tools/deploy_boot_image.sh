#!/usr/bin/env bash
set -euo pipefail
HOST="${HERRIJ_HOST:-dylan@herrij.local}"
SRC="$(cd "$(dirname "$0")/../.." && pwd)/μαθθαῖον.png"
GATEWAY="$(cd "$(dirname "$0")/.." && pwd)"
test -f "$SRC"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp "$SRC" "$STAGE/boot.png.upload"
scp "$STAGE/boot.png.upload" "$GATEWAY/tools/show_boot_image.sh" \
  "$GATEWAY/systemd/herrij-boot-display.service" \
  "${HOST}:/tmp/"
ssh "$HOST" 'sudo bash -s' <<'EOS'
set -euo pipefail
install -d -m755 /usr/local/lib/herrij-image
install -m644 /tmp/boot.png.upload /usr/local/lib/herrij-image/boot.png
install -m755 /tmp/show_boot_image.sh /usr/local/lib/herrij-image/show_boot_image.sh
install -m644 /tmp/herrij-boot-display.service /etc/systemd/system/herrij-boot-display.service
systemctl daemon-reload
systemctl enable --now herrij-boot-display.service
systemctl restart herrij-boot-display.service
EOS
ssh "$HOST" 'sudo systemctl restart herrij-image.service 2>/dev/null || true'
echo "Boot image: /usr/local/lib/herrij-image/boot.png"
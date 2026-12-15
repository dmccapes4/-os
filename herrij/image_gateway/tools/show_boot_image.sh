#!/bin/sh
# Paint the Herrij boot PNG on the SPI framebuffer (480x320).
set -eu
IMG="${HERRIJ_BOOT_IMAGE:-/usr/local/lib/herrij-image/boot.png}"
FB="${HERRIJ_FRAMEBUFFER:-/dev/fb0}"
W="${HERRIJ_DISPLAY_WIDTH:-480}"
H="${HERRIJ_DISPLAY_HEIGHT:-320}"
test -r "$IMG" || exit 0
test -c "$FB" || exit 0
BLANK="/sys/class/graphics/$(basename "$FB")/blank"
test -w "$BLANK" && echo 0 >"$BLANK" 2>/dev/null || true
exec ffmpeg -hide_banner -loglevel error -nostdin -y \
  -i "$IMG" \
  -vf "scale=${W}:${H}:force_original_aspect_ratio=decrease,pad=${W}:${H}:(ow-iw)/2:(oh-ih)/2" \
  -pix_fmt bgra -f fbdev "$FB"
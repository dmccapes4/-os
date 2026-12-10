#!/usr/bin/env bash
# Install nginx vhost for gadget.dylanmccapes.systems/video.
# Backend runs as unprivileged user systemd unit (gadget-video.service on 127.0.0.1:8778).
#
# Run:
#   sudo bash /home/dylanmccapes/dev/kyrios-os/gadget/video_service/deploy.sh
set -euo pipefail

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  echo "Run with sudo:  sudo bash $0" >&2
  exit 1
fi

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SITE="gadget.dylanmccapes.systems"
NGINX_SRC="$DIR/nginx-gadget.conf"
OWNER="dylanmccapes"
OWNER_HOME="$(getent passwd "$OWNER" | cut -d: -f6)"

[[ -f "$NGINX_SRC" ]] || { echo "Missing $NGINX_SRC" >&2; exit 1; }
[[ -f /etc/ssl/cloudflare/origin.pem ]] || {
  echo "Missing Cloudflare Origin CA cert at /etc/ssl/cloudflare/origin.pem" >&2
  exit 1
}

echo "-> Installing nginx vhost $SITE"
install -m 644 "$NGINX_SRC" "/etc/nginx/sites-available/$SITE"
ln -sf "/etc/nginx/sites-available/$SITE" "/etc/nginx/sites-enabled/$SITE"

if [[ -n "$OWNER_HOME" ]]; then
  install -d -m 755 -o "$OWNER" -g "$OWNER" "$OWNER_HOME/.nakatomi-secrets/nginx"
  install -m 644 -o "$OWNER" -g "$OWNER" "$NGINX_SRC" \
    "$OWNER_HOME/.nakatomi-secrets/nginx/$SITE"
fi

echo "-> Testing and reloading nginx"
nginx -t
systemctl reload nginx

echo ""
echo "✓ https://gadget.dylanmccapes.systems/video and /chat are live!"
echo "  Verify video:   curl -s https://gadget.dylanmccapes.systems/video/health"
echo "  Verify chat:    curl -s https://gadget.dylanmccapes.systems/chat/health"
echo "  Stream on GPi:  mpv \"https://gadget.dylanmccapes.systems/video?url=https://www.youtube.com/watch?v=jNQXAC9IVRw\""

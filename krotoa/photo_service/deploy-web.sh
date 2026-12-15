#!/bin/bash
# Install only the web route. The backend is an unprivileged user service.
set -euo pipefail
test "$(id -u)" = 0 || { echo "Run this script with sudo." >&2; exit 1; }
site=krotoa.dylanmccapes.systems
src=$(cd "$(dirname "$0")" && pwd)/nginx-krotoa.conf
test -f /etc/ssl/cloudflare/origin.pem
test -f /etc/ssl/cloudflare/origin.key
backup=$(mktemp -d /var/tmp/krotoa-nginx.XXXXXX)
if test -e "/etc/nginx/sites-available/$site"; then cp -a "/etc/nginx/sites-available/$site" "$backup/original"; fi
if test -e "/etc/nginx/sites-enabled/$site" || test -L "/etc/nginx/sites-enabled/$site"; then cp -a "/etc/nginx/sites-enabled/$site" "$backup/enabled"; fi
install -m644 "$src" "/etc/nginx/sites-available/$site"
ln -sfn "/etc/nginx/sites-available/$site" "/etc/nginx/sites-enabled/$site"
if ! nginx -t; then
    rm -f "/etc/nginx/sites-enabled/$site" "/etc/nginx/sites-available/$site"
    if test -e "$backup/original"; then cp -a "$backup/original" "/etc/nginx/sites-available/$site"; fi
    if test -e "$backup/enabled" || test -L "$backup/enabled"; then cp -a "$backup/enabled" "/etc/nginx/sites-enabled/$site"; fi
    exit 1
fi
systemctl reload nginx

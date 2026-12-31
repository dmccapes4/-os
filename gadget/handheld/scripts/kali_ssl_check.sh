#!/bin/bash
# Fetch the server's TLS certificate for one host and show when it expires.
set -u
hostport=${1:-}
if [ -z "$hostport" ]; then
    read -r -p 'host[:port] (default 443): ' hostport
fi
[ -n "$hostport" ] || { echo 'No host given.' >&2; exit 1; }
case "$hostport" in
    *:*) ;;
    *)   hostport="$hostport:443" ;;
esac
host=${hostport%:*}
timeout 8 openssl s_client -servername "$host" -connect "$hostport" </dev/null 2>/dev/null \
    | openssl x509 -noout -subject -issuer -dates -fingerprint -sha256

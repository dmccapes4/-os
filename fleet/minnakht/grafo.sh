#!/bin/sh
# Reconnect the preferred bonded keyboard; use Blueman for first-time pairing.
set -eu
address_file=${XDG_CONFIG_HOME:-$HOME/.config}/fleet/grafo-address
test -f "$address_file" || { echo 'Pair Grafo in Blueman, then save its address in ~/.config/fleet/grafo-address' >&2; exit 1; }
address=$(cat "$address_file")
printf '%s\n' "$address" | grep -Eq '^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$' || {
    echo 'Invalid saved Grafo address' >&2; exit 1;
}
exec bluetoothctl --timeout 20 connect "$address"

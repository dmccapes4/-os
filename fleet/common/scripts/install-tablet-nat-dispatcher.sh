#!/bin/bash
# One-time install for the NetworkManager dispatcher that keeps the tablet
# routed out through this workstation whenever it's plugged in.
# Run on heuristic-friction:
#     sudo bash fleet/common/scripts/install-tablet-nat-dispatcher.sh
set -euo pipefail
test "$(id -u)" = 0 || { echo 'run with sudo' >&2; exit 1; }

SRC=$(dirname "$(readlink -f "$0")")/50-tablet-usb-nat
DST=/etc/NetworkManager/dispatcher.d/50-tablet-usb-nat

test -f "$SRC" || { echo "missing $SRC" >&2; exit 1; }

install -o root -g root -m 0755 "$SRC" "$DST"
echo "installed $DST"

# NM refuses dispatchers that aren't root-owned and 0755; verify.
stat -c '%U:%G %a %n' "$DST"

echo
echo 'Triggering now so the tablet does not need a replug...'
IFACE=enx024f4e4e0002
if ip link show "$IFACE" >/dev/null 2>&1; then
    "$DST" "$IFACE" up \
        || echo "(dispatcher exited non-zero; see: journalctl -t tablet-usb-nat)"
else
    echo "(tablet iface $IFACE not present; NAT will engage on next plug)"
fi

echo
echo 'Tail of the dispatcher log:'
journalctl -t tablet-usb-nat --no-pager -n 20

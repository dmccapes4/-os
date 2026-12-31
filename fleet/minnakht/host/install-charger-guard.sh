#!/bin/bash
# install-charger-guard.sh — push the charger-guard service onto the live
# tablet without a reflash. Idempotent: safe to re-run.
#
# Usage from the workstation (once SSH is back):
#   bash fleet/minnakht/host/install-charger-guard.sh
#
# It does three things:
#   1. Copies the guard script + systemd unit to the tablet
#   2. Enables the unit (so it runs on every subsequent boot)
#   3. Tells you the current cmdline so we can verify androidboot.mode
#      actually shows 'charger' when the device boots from charger insertion
#      (vs 'normal' or absent when the power button was used).

set -euo pipefail

HOST=${HOST:-root@172.16.44.1}
HERE=$(cd "$(dirname "$0")/.." && pwd)
GUARD_SRC=$HERE/image/mkosi.extra/usr/local/libexec/minnakht/charger-guard
UNIT_SRC=$HERE/image/mkosi.extra/usr/lib/systemd/system/minnakht-charger-guard.service

test -r "$GUARD_SRC" || { echo "missing $GUARD_SRC"; exit 2; }
test -r "$UNIT_SRC"  || { echo "missing $UNIT_SRC"; exit 2; }

echo "==> pushing to $HOST"
scp -q "$GUARD_SRC" "$HOST":/tmp/charger-guard
scp -q "$UNIT_SRC"  "$HOST":/tmp/minnakht-charger-guard.service

ssh "$HOST" bash <<'EOF'
set -euo pipefail
install -D -m 0755 -o root -g root /tmp/charger-guard /usr/local/libexec/minnakht/charger-guard
install -D -m 0644 -o root -g root /tmp/minnakht-charger-guard.service /usr/lib/systemd/system/minnakht-charger-guard.service
rm -f /tmp/charger-guard /tmp/minnakht-charger-guard.service
systemctl daemon-reload
systemctl enable minnakht-charger-guard.service
echo
echo '== current kernel cmdline =='
cat /proc/cmdline
echo
echo '== what boot mode did LK pass this time? =='
tr ' ' '\n' < /proc/cmdline | grep -i androidboot || echo '(no androidboot.* keys on cmdline — see note below)'
echo
echo 'If androidboot.mode=charger shows up on the NEXT boot after a'
echo 'power-cable-insert, the guard will fire and poweroff automatically.'
echo 'If no androidboot.* keys ever show up, the ONN LK does not pass this'
echo 'signal and we need a different heuristic.'
EOF

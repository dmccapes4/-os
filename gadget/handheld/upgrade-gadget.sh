#!/usr/bin/env bash
# Push handheld tree to Gadget and run install-handheld.sh.
# Usage: ./upgrade-gadget.sh [user@host]
set -euo pipefail

HOST="${1:-gadget}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HANDHELD="$ROOT/gadget/handheld"
REMOTE_DIR="~/gpi"

SSH=(ssh -o ConnectTimeout=10 -o BatchMode=yes)
RSYNC_RSH="ssh -o ConnectTimeout=10 -o BatchMode=yes"
if [[ -f "${HOME}/.ssh/id_ed25519_gadget" ]]; then
	SSH=(ssh -o ConnectTimeout=10 -o BatchMode=yes -i "${HOME}/.ssh/id_ed25519_gadget" -o IdentitiesOnly=yes)
	RSYNC_RSH="ssh -o ConnectTimeout=10 -o BatchMode=yes -i ${HOME}/.ssh/id_ed25519_gadget -o IdentitiesOnly=yes"
fi

echo "==> sync $HANDHELD -> $HOST:$REMOTE_DIR/"
"${SSH[@]}" "$HOST" "mkdir -p $REMOTE_DIR"
rsync -az --delete -e "$RSYNC_RSH" \
	--exclude '__pycache__' --exclude '*.pyc' --exclude '.pytest_cache' \
	"$HANDHELD/" "$HOST:$REMOTE_DIR/handheld/"

echo "==> install-handheld.sh on $HOST"
"${SSH[@]}" "$HOST" "sudo bash $REMOTE_DIR/handheld/install-handheld.sh dylan"

echo "==> verify"
"${SSH[@]}" "$HOST" 'bash -s' <<'EOF'
set -e
hostname
test -f /opt/gpi-pad/radio_deck.py
test -f /scripts/adelaine_ble_cmd.py
python3 -c 'import bleak'
systemctl is-enabled bluetooth
systemctl is-enabled gpi-bluetooth-boot.service
EOF

echo "Upgrade complete."

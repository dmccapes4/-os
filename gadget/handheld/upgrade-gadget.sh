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
for key in "${HOME}/.ssh/id_ed25519_gadget" "${HOME}/.ssh/id_gadget"; do
	if [[ -f "$key" ]]; then
		SSH=(ssh -o ConnectTimeout=10 -o BatchMode=yes -i "$key" -o IdentitiesOnly=yes)
		RSYNC_RSH="ssh -o ConnectTimeout=10 -o BatchMode=yes -i $key -o IdentitiesOnly=yes"
		break
	fi
done

echo "==> sync $HANDHELD -> $HOST:$REMOTE_DIR/"
"${SSH[@]}" "$HOST" "mkdir -p $REMOTE_DIR/gadget/handheld $REMOTE_DIR/fleet/common"
rsync -az --delete -e "$RSYNC_RSH" \
	--exclude '__pycache__' --exclude '*.pyc' --exclude '.pytest_cache' \
	"$HANDHELD/" "$HOST:$REMOTE_DIR/gadget/handheld/"

rsync -az -e "$RSYNC_RSH" "$ROOT/fleet/common/make_targets.py" "$HOST:$REMOTE_DIR/fleet/common/"

echo "==> install-handheld.sh on $HOST"
"${SSH[@]}" "$HOST" "sudo bash $REMOTE_DIR/gadget/handheld/install-handheld.sh dylan"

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

#!/usr/bin/env bash
# Launch Adelaine radio key picker (A/B/X/Y). No typing required.
# Prefer pygame radio_deck; Terminal [R] uses the in-process path via xterm_gamepad.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PAD_CANDIDATES=(
	"$HOME/kyrios-os/gadget/handheld/pad/radio_deck.py"
	/opt/gpi-pad/radio_deck.py
	"${SCRIPT_DIR}/../pad/radio_deck.py"
)

if [[ -n "${DISPLAY:-}" ]]; then
	for deck in "${PAD_CANDIDATES[@]}"; do
		if [[ -f "$deck" ]]; then
			exec python3 "$deck"
		fi
	done
fi

# No DISPLAY / deck missing: still print the key map (SSH fallback only).
exec "$SCRIPT_DIR/adelaine.sh" radio

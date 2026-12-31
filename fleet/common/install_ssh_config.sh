#!/usr/bin/env bash
# Install fleet SSH config into ~/.ssh.
#
# Places fleet.conf at ~/.ssh/config.d/fleet.conf and ensures ~/.ssh/config
# contains `Include ~/.ssh/config.d/fleet.conf` at the top. Idempotent.
#
# No root needed — writes to $HOME/.ssh only. OpenSSH requires ~/.ssh and
# its contents to be 0700 / 0600; this script enforces that.
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/ssh_config.d"
SSH_DIR="${SSH_DIR:-$HOME/.ssh}"
CFG="$SSH_DIR/config"
INCLUDE_DIR="$SSH_DIR/config.d"
INCLUDE_LINE="Include ${INCLUDE_DIR}/fleet.conf"
MARK_BEGIN="# >>> fleet (auto-managed by fleet/common/install_ssh_config.sh) >>>"
MARK_END="# <<< fleet <<<"

mkdir -p "$SSH_DIR" "$INCLUDE_DIR"
chmod 0700 "$SSH_DIR" "$INCLUDE_DIR"

install -m 0600 "$SRC_DIR/fleet.conf" "$INCLUDE_DIR/fleet.conf"

touch "$CFG"
chmod 0600 "$CFG"
if grep -Fq "$MARK_BEGIN" "$CFG"; then
    # Already installed; nothing to do. (fleet.conf itself was refreshed above.)
    :
else
    tmp=$(mktemp)
    {
        echo "$MARK_BEGIN"
        echo "$INCLUDE_LINE"
        echo "$MARK_END"
        echo
        cat "$CFG"
    } > "$tmp"
    install -m 0600 "$tmp" "$CFG"
    rm -f "$tmp"
fi

echo "Installed: $INCLUDE_DIR/fleet.conf"
echo "Updated:   $CFG"
echo
echo "Try one:"
echo "  ssh lucifer hostname"
echo "  ssh 2nd hostname"
echo "  ssh hf hostname"

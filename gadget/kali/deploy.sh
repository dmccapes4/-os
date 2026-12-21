#!/bin/bash
# Copy an explicit source manifest, dereferencing the shared BLE helper symlink.
# Keep credentials, installed packages and unrelated files on the device intact.
set -euo pipefail
cd -- "$(dirname -- "$0")"
device=${1:-}
if [[ ! $device =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.@:-]*$ ]]; then
    echo 'Usage: make deploy DEVICE=kali@HOST [SSH_KEY=/path/to/private-key]' >&2
    exit 2
fi
ssh_args=(-o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8
          -o ServerAliveInterval=10 -o ServerAliveCountMax=2)
if [[ -n ${SSH_KEY:-} ]]; then
    ssh_args+=(-i "$SSH_KEY" -o IdentitiesOnly=yes -o IdentityAgent=none)
fi
printf -v transport '%q ' ssh "${ssh_args[@]}"
rsync --checksum --copy-links --files-from=deploy-files.txt -e "$transport" ./ "$device:./"
ssh "${ssh_args[@]}" "$device" 'make test && sudo -n make apply'

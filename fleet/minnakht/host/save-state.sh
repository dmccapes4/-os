#!/bin/bash
# Copy the running tablet's identity to this machine, for write-card.sh.
# Run on the workstation, no sudo:  ./save-state.sh
# Holds private keys: SSH host key, fleet key, and Bluetooth bonds.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
out=~/dev/device-backups/minnakht-state-$(date +%Y%m%d-%H%M%S).tar
ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$PWD/../vm/_build/tablet_known_hosts" root@172.16.44.1 \
    'tar -C / -c etc/ssh/ssh_host_ed25519_key etc/ssh/ssh_host_ed25519_key.pub root/.ssh/authorized_keys \
     var/lib/bluetooth home/minnakht/.ssh home/minnakht/.local/state/minnakht' > "$out.part"
tar -tf "$out.part" > /dev/null
mv "$out.part" "$out"
echo "Saved $out"

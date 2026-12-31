#!/bin/bash
# ARP sweep: finds every device that answers on the local link, with MAC and
# vendor. Catches hosts a ping scan misses.
set -u
if command -v arp-scan >/dev/null; then
    if sudo -n true 2>/dev/null; then
        sudo arp-scan --localnet --retry=1 --interval=5
    else
        echo 'arp-scan needs root. Run: sudo arp-scan --localnet' >&2
        exit 1
    fi
else
    echo '(arp-scan missing: showing the kernel ARP table instead)'
    ip -4 neigh show
fi

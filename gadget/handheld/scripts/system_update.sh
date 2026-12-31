#!/bin/bash
# Refresh package indexes and list what would be upgraded. Does not upgrade.
set -u
if ! sudo -n true 2>/dev/null; then
    echo 'apt update needs root; sudo is not available without a prompt.' >&2
    exit 1
fi
sudo apt-get update -qq
echo
apt list --upgradable 2>/dev/null | tail -n +2

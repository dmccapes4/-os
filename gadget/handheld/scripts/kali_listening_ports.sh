#!/bin/bash
# What is listening for connections on this device.
set -u
if sudo -n true 2>/dev/null; then
    sudo ss -tulpnH | sort -k 5
else
    ss -tulnH | sort -k 5
    echo
    echo '(process names hidden: run with sudo to see them)'
fi

#!/bin/bash
# Capture 50 packets on every interface and print a summary. Read only.
set -u
command -v tcpdump >/dev/null || { echo 'Install tcpdump.' >&2; exit 1; }
if sudo -n true 2>/dev/null; then
    sudo tcpdump -i any -n -c 50 -q 'not port 22'
else
    echo 'tcpdump needs root; sudo not available without a prompt.' >&2
    exit 1
fi

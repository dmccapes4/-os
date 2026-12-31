#!/bin/bash
# Full top-1000 TCP scan of one host. Asks for the host, then runs nmap with
# version detection and default scripts. This needs root for a SYN scan; falls
# back to a connect scan if sudo is not available without a prompt.
set -u
command -v nmap >/dev/null || { echo 'Install nmap: sudo apt install nmap' >&2; exit 1; }
host=${1:-}
if [ -z "$host" ]; then
    read -r -p 'Host or IP to scan: ' host
fi
if [ -z "$host" ]; then
    echo 'No host given.' >&2; exit 1
fi
if sudo -n true 2>/dev/null; then
    sudo nmap -sS -sV -sC -T4 --max-retries 2 --host-timeout 90s -Pn "$host"
else
    echo '(root unavailable, using TCP connect scan)'
    nmap -sT -sV -sC -T4 --max-retries 2 --host-timeout 90s -Pn "$host"
fi

#!/bin/bash
# Fast host discovery on the current subnet. No port probing, no root needed.
set -u
command -v nmap >/dev/null || { echo 'Install nmap: sudo apt install nmap' >&2; exit 1; }
net=$("$(dirname "$0")/kali_subnet.sh") || exit 1
echo "Discovering hosts on $net"
nmap -sn -T4 --max-retries 1 --host-timeout 10s "$net"

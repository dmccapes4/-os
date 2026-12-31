#!/bin/bash
set -u
command -v whois >/dev/null || { echo 'Install whois: sudo apt install whois' >&2; exit 1; }
name=${1:-}
if [ -z "$name" ]; then
    read -r -p 'Domain or IP: ' name
fi
[ -n "$name" ] || { echo 'No name given.' >&2; exit 1; }
whois "$name" | sed -n '1,80p'

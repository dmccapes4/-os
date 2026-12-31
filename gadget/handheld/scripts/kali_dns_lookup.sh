#!/bin/bash
set -u
name=${1:-}
if [ -z "$name" ]; then
    read -r -p 'Name to look up: ' name
fi
[ -n "$name" ] || { echo 'No name given.' >&2; exit 1; }
if command -v dig >/dev/null; then
    dig +nocmd +noall +answer +authority "$name" ANY
    echo
    dig +short "$name" MX
else
    getent hosts "$name" || true
    host "$name" 2>/dev/null || true
fi

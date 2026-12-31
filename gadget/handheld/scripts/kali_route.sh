#!/bin/bash
# Current routes plus where this device goes to reach a few well-known addresses.
set -u
echo '== routing table'
ip -4 route; echo; ip -6 route 2>/dev/null | head
echo
echo '== default route via'
ip route get 1.1.1.1 2>/dev/null; ip -6 route get 2606:4700:4700::1111 2>/dev/null

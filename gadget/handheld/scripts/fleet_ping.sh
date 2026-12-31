#!/bin/bash
# Ping every known fleet device by its home-network address and report which
# ones answer. Read only; no scanning of other hosts.
set -u
declare -A H=(
    [adelaine]=10.0.0.240
    [minnakht]=10.0.0.122
    [krotoa]=10.42.0.1
    [heuristic-friction]=10.0.0.250
    [lightbringer]=10.0.0.199
)
printf '%-18s %-15s %s\n' DEVICE IP RTT
for name in "${!H[@]}"; do
    ip=${H[$name]}
    rtt=$(ping -n -c1 -W1 "$ip" 2>/dev/null | awk -F'[=/ ]' '/time=/{print $(NF-1)" ms"; exit}')
    printf '%-18s %-15s %s\n' "$name" "$ip" "${rtt:-no answer}"
done

#!/bin/bash
# Print the device's current IPv4 subnet in CIDR form, e.g. 10.0.0.0/24.
# All the other Kali recipes use this as their target when the operator does
# not specify one, so a defensive scan can never hit a stranger's network.
set -u
iface=$(ip route show default | awk '{print $5; exit}')
if [ -z "${iface:-}" ]; then
    echo 'No default route; join a network first.' >&2
    exit 1
fi
cidr=$(ip -4 -o addr show dev "$iface" scope global | awk 'NR==1 {print $4}')
if [ -z "$cidr" ]; then
    echo "No IPv4 address on $iface." >&2
    exit 1
fi
python3 - "$cidr" <<'PY'
import ipaddress, sys
net = ipaddress.ip_network(sys.argv[1], strict=False)
print(net.with_prefixlen)
PY

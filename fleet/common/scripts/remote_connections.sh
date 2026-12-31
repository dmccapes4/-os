#!/usr/bin/env bash
# remote_connections.sh — Established network connections and listening ports.
set -u
uname_s=$(uname -s 2>/dev/null || echo unknown)

echo "== listening (tcp/udp)"
if command -v ss >/dev/null 2>&1; then
    ss -tulnH 2>/dev/null | awk '{printf "%-6s %-25s %s\n",$1,$5,$7}' | sort -u | head -25
else
    netstat -an 2>/dev/null | awk '/LISTEN/{printf "%-6s %s\n",$1,$4}' | sort -u | head -25
fi

echo
echo "== established"
if command -v ss >/dev/null 2>&1; then
    ss -tnH state established 2>/dev/null | awk '{printf "%-25s <-> %s\n",$3,$4}' | head -25
else
    netstat -an 2>/dev/null | awk '/ESTABLISHED/{printf "%-25s <-> %s\n",$4,$5}' | head -25
fi

echo
echo "== routes (default)"
if [ "$uname_s" = Darwin ]; then
    netstat -rn -f inet 2>/dev/null | awk 'NR<3 || /default/' | head -5
else
    ip route show default 2>/dev/null
fi

echo
echo "== DNS resolvers"
if command -v scutil >/dev/null 2>&1; then
    scutil --dns 2>/dev/null | grep 'nameserver\[' | head -5
else
    cat /etc/resolv.conf 2>/dev/null | grep -E '^nameserver' | head -5
fi

echo
echo "== arp"
if [ "$uname_s" = Darwin ]; then
    arp -an 2>/dev/null | head -20
else
    ip -4 neigh show 2>/dev/null | head -20
fi

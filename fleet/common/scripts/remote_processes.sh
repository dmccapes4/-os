#!/usr/bin/env bash
# remote_processes.sh — Top processes, user-focused. Runs over SSH on any host.
set -u
uname_s=$(uname -s 2>/dev/null || echo unknown)

echo "== top 20 by RSS"
if [ "$uname_s" = Darwin ]; then
    ps -A -o rss,pid,user,%cpu,%mem,comm | sort -rn | head -21
else
    ps -A -o rss,pid,user,%cpu,%mem,comm --sort=-rss | head -21
fi

echo
echo "== top 20 by CPU"
if [ "$uname_s" = Darwin ]; then
    ps -A -o %cpu,pid,user,rss,comm | sort -rn | head -21
else
    ps -A -o %cpu,pid,user,rss,comm --sort=-%cpu | head -21
fi

echo
echo "== my processes"
me=$(id -un)
ps -u "$me" -o pid,%cpu,%mem,rss,etime,comm 2>/dev/null | head -20

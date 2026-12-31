#!/usr/bin/env bash
# remote_status.sh — portable one-screen health probe meant to be run OVER SSH
# on any fleet host: Linux (Pop!_OS, Arch, Debian, Kali) or macOS.
#
# Designed to stay small, print strictly to stdout, and never error out. Each
# section is wrapped so a missing tool on one host does not break the rest.
set -u

say() { printf '== %s\n' "$*"; }
try() { "$@" 2>/dev/null || true; }

uname_s=$(uname -s 2>/dev/null || echo unknown)

say host
try hostname
try uptime
try uname -srvm
if [ -r /etc/os-release ]; then
    . /etc/os-release
    printf '%s %s\n' "${NAME:-?}" "${VERSION:-}"
fi

say load
if [ "$uname_s" = Darwin ]; then
    try sysctl -n vm.loadavg
    try sysctl -n hw.ncpu
else
    try cat /proc/loadavg
    try nproc
fi

say memory
if [ "$uname_s" = Darwin ]; then
    try vm_stat | head -8
else
    try free -h
fi

say disk
try df -h / 2>/dev/null | head -2
if [ -d /home ] && [ "$(stat -c %m /home 2>/dev/null || echo /)" != "/" ]; then
    try df -h /home | tail -1
fi

say mounts
if [ "$uname_s" = Darwin ]; then
    try mount | grep -vE '^(devfs|map |/dev/disk1s)' | head -15
else
    try findmnt -t 'nosquashfs,notmpfs,nodevtmpfs,nocgroup,nocgroup2,nopstore,nobpf,noproc,nosysfs,nodebugfs,nosecurityfs,nohugetlbfs,nomqueue,noconfigfs,nofusectl,nofuse.portal' -o TARGET,SOURCE,FSTYPE,OPTIONS | head -20
fi

say usb
if [ "$uname_s" = Darwin ]; then
    try system_profiler SPUSBDataType 2>/dev/null | grep -E "Product ID|Vendor ID|Manufacturer|Location ID" | head -20
else
    try lsusb 2>/dev/null | grep -vE 'root hub' | head -15
fi

say network
if [ "$uname_s" = Darwin ]; then
    try ifconfig | awk '/^[a-z0-9]+:/{iface=$1} /inet /{print iface,$0}' | head -10
else
    try ip -br -4 addr | grep -vE '^lo'
fi
if command -v ss >/dev/null 2>&1; then
    try ss -tulnH | awk '{print $1,$5}' | sort -u | head -15
elif [ "$uname_s" = Darwin ]; then
    try netstat -an -p tcp | awk '/LISTEN/{print $4}' | sort -u | head -15
fi

say processes
# Top 10 by RSS, portable
try ps -A -o rss,pid,comm 2>/dev/null | sort -rn | head -11

say services
if command -v systemctl >/dev/null 2>&1; then
    try systemctl --failed --no-legend --no-pager | head -10
    try systemctl list-units --type=service --state=running --no-legend --no-pager | head -10
elif [ "$uname_s" = Darwin ]; then
    try launchctl list | awk '$2 ~ /^[1-9]/ {print $0}' | head -10
fi

say last-logins
try last -n 5 2>/dev/null

#!/bin/bash
set -u
df -hT -x tmpfs -x devtmpfs -x squashfs
echo
echo '== largest dirs under /home'
du -xhd1 "$HOME" 2>/dev/null | sort -h | tail -10

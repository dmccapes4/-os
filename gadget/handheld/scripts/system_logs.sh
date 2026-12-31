#!/bin/bash
# Warnings and errors from the current boot's journal.
set -u
if command -v journalctl >/dev/null; then
    journalctl -b -p warning --no-pager -n 60
else
    dmesg -T --level=err,warn 2>/dev/null | tail -60
fi

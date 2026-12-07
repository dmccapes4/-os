#!/usr/bin/env bash
set -euo pipefail

# Stream live BLE notifications from "Pico2W-Meter" via onyx (kali@10.0.0.120).
# Optional args (e.g. CLOCK, READ, LED ON, LED OFF) are sent on connect.
TTY_OPT=()
if [ -t 0 ]; then
  TTY_OPT=(-t)
fi

exec ssh "${TTY_OPT[@]}" -o BatchMode=yes -o ConnectTimeout=8 -o BindInterface=wlxe84e06724684 \
  kali@10.0.0.120 python3 /home/kali/clean-pico2w/tail_ble.py "$@"

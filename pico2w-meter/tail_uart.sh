#!/usr/bin/env bash
set -euo pipefail

PORT=${1:-/dev/ttyUSB0}
stty -F "$PORT" 115200 cs8 -cstopb -parenb raw -echo
exec cat "$PORT"

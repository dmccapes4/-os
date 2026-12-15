#!/bin/bash
set -euo pipefail
seconds="${1:-}"
if [[ -z "$seconds" ]]; then
    read -r -p 'Seconds between photos (1 = 1 Hz, range 1–3600): ' seconds
fi
exec "$(dirname "$0")/adelaine.sh" interval "$seconds"

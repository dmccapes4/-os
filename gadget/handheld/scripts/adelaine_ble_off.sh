#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/.adelaine_lib.sh"
host=$(adelaine_resolve_host) || { echo 'No SSH path; leaving BLE enabled.' >&2; exit 1; }
adelaine_ctl_ssh "$host" ble-off

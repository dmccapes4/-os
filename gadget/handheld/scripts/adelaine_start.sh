#!/usr/bin/env bash
# Compat: start only (prefer full setup via [A])
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=.adelaine_lib.sh
source "$SCRIPT_DIR/.adelaine_lib.sh"
adelaine_banner "start"
out=$(adelaine_cmd start)
printf '  %s\n\n' "$out"

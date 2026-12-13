#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=.adelaine_lib.sh
source "$SCRIPT_DIR/.adelaine_lib.sh"
adelaine_banner "BLE off"
if ! host=$(adelaine_resolve_host); then
	printf '  \033[1;31mNo HTTP path — refusing to kill BLE.\033[0m\n\n'
	exit 1
fi
code=$(curl -4 -s -o /dev/null -w '%{http_code}' --connect-timeout 3 --max-time 8 \
	"http://${host}/media/latest" || echo 000)
if [[ "$code" != "200" ]]; then
	printf '  \033[1;33mAbort\033[0m — media HTTP %s\n\n' "$code"
	exit 1
fi
printf '  %s\n\n' "$(adelaine_ctl_http "$host" ble-off)"

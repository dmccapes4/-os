#!/usr/bin/env bash
# Shared helpers for Adelaine Terminal Script Deck buttons.
# Prefer HTTP when Wi-Fi is up; fall back to BLE GATT when offline.
# Always force IPv4 — mDNS AAAA / SLAAC can steal curl onto a dead v6 path.

adelaine_candidate_hosts() {
	local -a hosts=()
	[[ -n "${ADELAINE_HOST:-}" ]] && hosts+=("$ADELAINE_HOST")
	hosts+=(10.0.0.241 10.42.0.199 adelaine.local adelaine)
	printf '%s\n' "${hosts[@]}"
}

adelaine_resolve_host() {
	local host code
	if [[ -n "${ADELAINE_HOST:-}" ]]; then
		printf '%s\n' "$ADELAINE_HOST"
		return 0
	fi
	while IFS= read -r host; do
		[[ -z "$host" ]] && continue
		# Media only — never probe /control?cmd=status (CGI self-request deadlock).
		code=$(curl -4 -s -o /dev/null -w '%{http_code}' --connect-timeout 1 --max-time 2 \
			"http://${host}/media/latest" 2>/dev/null || echo 000)
		if [[ "$code" == "200" || "$code" == "404" ]]; then
			printf '%s\n' "$host"
			return 0
		fi
	done < <(adelaine_candidate_hosts)
	return 1
}

# Map logical verb -> HTTP /control?cmd= and BLE write payload.
adelaine_map_cmd() {
	local verb="$1"
	case "$verb" in
		home|connect-home) printf 'connect-home home' ;;
		hotspot|connect-hotspot) printf 'connect-hotspot hotspot' ;;
		disconnect) printf 'disconnect disconnect' ;;
		net-status|status-net) printf 'net-status status' ;;
		start) printf 'start start' ;;
		status) printf 'status status' ;;
		led-toggle) printf 'led-toggle led-toggle' ;;
		led-on) printf 'led-on led-on' ;;
		led-off) printf 'led-off led-off' ;;
		ble-off) printf 'ble-off ble-off' ;;
		ble-on) printf 'ble-on ble-on' ;;
		scan|wifi-scan) printf 'scan scan' ;;
		*) printf '%s %s' "$verb" "$verb" ;;
	esac
}

adelaine_ctl_http() {
	local host="$1" http_cmd="$2" max_t=90
	# Keep Gadget responsive: status/scan must not sit on a wedged CGI.
	case "$http_cmd" in
		status|net-status) max_t=6 ;;
		scan|wifi-scan) max_t=35 ;;
		led-toggle|led-on|led-off|start) max_t=20 ;;
		disconnect) max_t=8 ;;
	esac
	curl -4 -sS --connect-timeout 4 --max-time "$max_t" \
		"http://${host}/control?cmd=${http_cmd}"
}

adelaine_ctl_ble() {
	local ble_cmd="$1"
	local helper
	helper="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/adelaine_ble_cmd.py"
	if [[ ! -x "$helper" ]]; then
		chmod +x "$helper" 2>/dev/null || true
	fi
	if [[ ! -f "$helper" ]]; then
		printf 'err ble helper missing\n' >&2
		return 1
	fi
	python3 "$helper" "$ble_cmd"
}

adelaine_cmd() {
	local verb="$1" mapped http_cmd ble_cmd host
	mapped=$(adelaine_map_cmd "$verb")
	http_cmd=${mapped%% *}
	ble_cmd=${mapped#* }
	if host=$(adelaine_resolve_host); then
		printf 'via http://%s\n' "$host" >&2
		adelaine_ctl_http "$host" "$http_cmd"
		return $?
	fi
	printf 'via ble\n' >&2
	adelaine_ctl_ble "$ble_cmd"
}

adelaine_banner() {
	printf '\n\033[1;35m=== ADELAINE · %s ===\033[0m\n' "$1"
}

#!/usr/bin/env bash
# Adelaine quick commands — Gadget is the control owner.
# Usage: adelaine.sh setup|monitor|retrieve|recover|radio|disconnect|led|help
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=.adelaine_lib.sh
source "$SCRIPT_DIR/.adelaine_lib.sh"

HOME_HOST_HINT="${ADELAINE_HOST:-10.0.0.241}"
HOME_SSID="${ADELAINE_HOME_SSID:-Breakdown}"
HOTSPOT_SSID="${ADELAINE_HOTSPOT_SSID:-Krotoa}"

usage() {
	cat <<'EOF'
Adelaine quick commands (Gadget-owned):

  setup      Connect Breakdown + start capture/lighttpd; confirm /media
  monitor    Show Wi-Fi + service + media status (BLE if offline)
  retrieve   Fetch /media/latest and show fullscreen
  recover    BLE/HTTP reconnect home, restart stack, LED off, confirm media
  radio      Key picker (Flag→Script Deck→Start, or System menu)
  disconnect Bring Adelaine wlan0 down (BLE preferred; keeps BLE agent up)
  scan       Wi-Fi scan via BLE/HTTP (SSIDs + signal)
  led        Toggle webcam LED
  help       This text

Terminal: A=setup  B=retrieve  X=monitor  Y=recover  ·  R/L=scroll
Adelaine Radio: Flag (Script Deck) → Start · or System menu → Adelaine Radio
EOF
}

wait_http() {
	local tries="${1:-30}" i host
	for ((i = 1; i <= tries; i++)); do
		if host=$(adelaine_resolve_host); then
			printf '%s\n' "$host"
			return 0
		fi
		sleep 1
	done
	return 1
}

cmd_setup() {
	adelaine_banner "setup"
	printf '  1/3 connect home (Breakdown) — BLE if offline...\n'
	# Prefer BLE for association so we are not depending on a dead HTTP path.
	out=$(adelaine_ctl_ble home 2>/dev/null || adelaine_cmd home || true)
	printf '  %s\n' "$out"

	printf '  2/3 waiting for HTTP at %s...\n' "$HOME_HOST_HINT"
	if ! host=$(wait_http 45); then
		printf '  \033[1;31mFAIL\033[0m — no HTTP after connect. Is BLE paired / Breakdown up?\n\n'
		return 1
	fi
	printf '  host=%s\n' "$host"

	printf '  3/3 start capture + lighttpd...\n'
	out=$(adelaine_ctl_http "$host" start || adelaine_cmd start)
	printf '  %s\n' "$out"

	code=$(curl -4 -s -o /dev/null -w '%{http_code}' --connect-timeout 4 --max-time 10 \
		"http://${host}/media/latest" || echo 000)
	if [[ "$code" == "200" ]]; then
		printf '  \033[1;32mOK\033[0m — setup complete. [B] retrieve · [X] monitor · [Y] recover\n\n'
		return 0
	fi
	printf '  \033[1;33mWARN\033[0m — media HTTP %s. Try [Y] recover.\n\n' "$code"
	return 1
}

cmd_monitor() {
	adelaine_banner "monitor"
	# Prefer BLE, then net-status (avoids legacy CGI status self-deadlock).
	out=$(adelaine_ctl_ble status 2>/dev/null || true)
	if [[ -z "$out" ]] && host=$(adelaine_resolve_host); then
		out=$(adelaine_ctl_http "$host" net-status 2>/dev/null || true)
		[[ -z "$out" ]] && out=$(adelaine_ctl_http "$host" status 2>/dev/null || true)
	fi
	printf '  %s\n' "${out:-err status unavailable}"
	if host=$(adelaine_resolve_host); then
		code=$(curl -4 -s -o /dev/null -w '%{http_code}' --connect-timeout 3 --max-time 8 \
			"http://${host}/media/latest" || echo 000)
		printf '  media: http://%s/media/latest → %s\n' "$host" "$code"
		printf '  tip:   Flag→Start Adelaine Radio · curl -4 -sI http://%s/media/latest\n\n' "$host"
	else
		printf '  media: unreachable over IP (System/Script Deck → Adelaine Radio · [Y] recover)\n\n'
	fi
}

cmd_retrieve() {
	adelaine_banner "retrieve"
	if ! host=$(adelaine_resolve_host); then
		printf '  \033[1;31mNo HTTP path.\033[0m Run [A] setup or [Y] recover first.\n\n'
		return 1
	fi
	tmp=/tmp/adelaine-latest.jpg
	printf '  GET http://%s/media/latest ...\n' "$host"
	code=$(curl -4 -sS -o "$tmp" -w '%{http_code}' --connect-timeout 4 --max-time 30 \
		"http://${host}/media/latest")
	img_id=$(curl -4 -sI --connect-timeout 3 --max-time 10 "http://${host}/media/latest" \
		| awk -F': ' 'tolower($1)=="x-adelaine-img-id"{gsub(/\r/,"",$2); print $2; exit}')
	if [[ "$code" != "200" || ! -s "$tmp" ]]; then
		printf '  \033[1;31mFailed\033[0m — HTTP %s\n\n' "$code"
		return 1
	fi
	bytes=$(wc -c <"$tmp" | tr -d ' ')
	printf '  \033[1;32mOK\033[0m — img_id=%s bytes=%s\n\n' "${img_id:-?}" "$bytes"
	if command -v mpv >/dev/null 2>&1; then
		exec mpv --no-config --fs --keep-open=yes --image-display-duration=inf \
			--osd-level=1 --osd-font-size=26 \
			--force-media-title="Adelaine ${img_id:-latest}" \
			"$tmp"
	fi
	if command -v ffplay >/dev/null 2>&1; then
		exec ffplay -fs -autoexit -loglevel warning -window_title "Adelaine ${img_id:-latest}" "$tmp"
	fi
	printf '  saved %s (no mpv/ffplay)\n\n' "$tmp"
}

cmd_recover() {
	adelaine_banner "recover"
	printf '  Reconnecting via BLE (home), then restarting stack...\n'
	out=$(adelaine_ctl_ble home 2>/dev/null || true)
	printf '  ble home: %s\n' "${out:-n/a}"

	if ! host=$(wait_http 50); then
		# Last resort: try HTTP control if somehow up under another name
		out=$(adelaine_cmd home 2>/dev/null || true)
		printf '  fallback home: %s\n' "${out:-n/a}"
		host=$(wait_http 20 || true)
	fi
	if [[ -z "${host:-}" ]]; then
		printf '  \033[1;31mFAIL\033[0m — cannot reach Adelaine over BLE→Wi-Fi. Check BLE pairing + Breakdown.\n\n'
		return 1
	fi

	printf '  host=%s — start + led-off...\n' "$host"
	printf '  %s\n' "$(adelaine_ctl_http "$host" start || true)"
	printf '  %s\n' "$(adelaine_ctl_http "$host" led-off || true)"
	printf '  %s\n' "$(adelaine_ctl_http "$host" status || adelaine_ctl_ble status || true)"

	code=$(curl -4 -s -o /dev/null -w '%{http_code}' --connect-timeout 4 --max-time 10 \
		"http://${host}/media/latest" || echo 000)
	if [[ "$code" == "200" ]]; then
		printf '  \033[1;32mRECOVERED\033[0m — media 200 at http://%s/media/latest\n\n' "$host"
		return 0
	fi
	printf '  \033[1;33mPartial\033[0m — host up but media=%s\n\n' "$code"
	return 1
}

cmd_disconnect() {
	adelaine_banner "disconnect"
	# Always prefer BLE so we do not kill the HTTP session mid-request.
	printf '  Bringing wlan0 down via BLE (agent stays up)...\n'
	out=$(adelaine_ctl_ble disconnect 2>/dev/null || true)
	if [[ -z "$out" ]]; then
		# Fire-and-forget HTTP; may not return.
		timeout 5 curl -4 -s "http://${HOME_HOST_HINT}/control?cmd=disconnect" >/dev/null 2>&1 || true
		out="ok disconnect (http best-effort)"
	fi
	printf '  %s\n\n' "$out"
}

cmd_scan() {
	adelaine_banner "wifi scan"
	# Prefer BLE so scan works while Adelaine is offline on Wi-Fi.
	out=$(adelaine_ctl_ble scan 2>/dev/null || adelaine_cmd scan)
	printf '  %s\n' "$out"
	printf '  tip: Flag→Script Deck→Start opens Adelaine Radio (A/B/X/Y)\n\n'
}

cmd_radio() {
	# Prefer the pygame key picker; this text path is SSH / no-DISPLAY only.
	if [[ -n "${DISPLAY:-}" ]]; then
		for deck in /opt/gpi-pad/radio_deck.py "$SCRIPT_DIR/../pad/radio_deck.py"; do
			if [[ -f "$deck" ]]; then
				exec python3 "$deck"
			fi
		done
	fi

	adelaine_banner "radio (no DISPLAY — key picker unavailable)"
	printf '  On Gadget: System menu → Adelaine Radio, or Flag → Script Deck → Start.\n'
	out=$(adelaine_ctl_ble scan 2>/dev/null || adelaine_cmd scan || true)
	printf '  %s\n\n' "${out:-err scan}"

	local breakdown_rssi="not seen" krotoa_rssi="not seen" tok ssid rssi
	if [[ "${out:-}" == *"ok scan"* ]]; then
		for tok in ${out#*ok scan }; do
			[[ "$tok" == *:* ]] || continue
			ssid="${tok%%:*}"
			rssi="${tok##*:}"
			ssid="${ssid//_/ }"
			case "${ssid,,}" in
				"${HOME_SSID,,}") breakdown_rssi="${rssi} dBm" ;;
				"${HOTSPOT_SSID,,}") krotoa_rssi="${rssi} dBm" ;;
			esac
		done
	fi

	cat <<EOF
  Face keys (when picker is up):
    [A]  Home · ${HOME_SSID}     (${breakdown_rssi})
    [B]  Hotspot · ${HOTSPOT_SSID}  (${krotoa_rssi})
    [X]  Disconnect
    [Y]  Rescan

EOF
}

cmd_led() {
	adelaine_banner "LED"
	out=$(adelaine_cmd led-toggle)
	printf '  %s\n\n' "$out"
}

main() {
	local op="${1:-help}"
	case "$op" in
		setup|a) cmd_setup ;;
		monitor|status|x) cmd_monitor ;;
		retrieve|latest|b) cmd_retrieve ;;
		recover|y) cmd_recover ;;
		radio|r) cmd_radio ;;
		disconnect) cmd_disconnect ;;
		scan|wifi-scan) cmd_scan ;;
		led) cmd_led ;;
		help|-h|--help) usage ;;
		*)
			usage >&2
			return 2
			;;
	esac
}

main "$@"

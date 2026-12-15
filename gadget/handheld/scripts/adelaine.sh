#!/usr/bin/env bash
# Script Deck controls. Retrieval saves to disk; the Photos app displays it.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/.adelaine_lib.sh"

store_latest() {
    local host="$1" store="${ADELAINE_IMAGE_DIR:-$HOME/adelaine-images}" info id size sum tmp
    info=$(adelaine_ssh_read "$host" /usr/local/sbin/adelaine-export info)
    read -r id size sum < <(python3 -c 'import json,sys; x=json.load(sys.stdin); print(x["id"],x["bytes"],x["sha256"])' <<<"$info")
    [[ "$id" =~ ^[1-9][0-9]{0,11}$ && "$size" =~ ^[0-9]+$ && "$sum" =~ ^[a-f0-9]{64}$ ]] || return 1
    mkdir -p "$store"
    tmp=$(mktemp "$store/.retrieving.XXXXXX")
    if ! adelaine_ssh_read "$host" /usr/local/sbin/adelaine-export image "$id" >"$tmp"; then
        rm -f "$tmp"; return 1
    fi
    if [[ "$(wc -c <"$tmp")" != "$size" || "$(sha256sum "$tmp" | cut -d' ' -f1)" != "$sum" ]]; then
        rm -f "$tmp"; echo 'Photo transfer failed checksum verification' >&2; return 1
    fi
    mv "$tmp" "$store/$id.jpg"
    printf 'Saved %s (%s bytes)\n' "$store/$id.jpg" "$size"
}
retrieve() {
    local host
    host=$(adelaine_resolve_host) || { echo 'Adelaine SSH unavailable; try setup.' >&2; return 1; }
    store_latest "$host"
}
monitor() {
    local host
    host=$(adelaine_resolve_host) || { echo 'Monitor: Adelaine SSH unavailable; try setup.' >&2; return 1; }
    adelaine_ssh_read "$host" /usr/local/sbin/adelaine-ctl status || echo 'Status unavailable; attempting photo retrieval.' >&2
    store_latest "$host"
}
setup() {
    local host
    if ! host=$(adelaine_resolve_host); then
        adelaine_ctl_ble home
        host=$(adelaine_resolve_host) || return 1
    fi
    adelaine_ctl_ssh "$host" start
    adelaine_ctl_ssh "$host" status
}
hotspot_test() (
    local seconds="${1:-75}" store="${ADELAINE_IMAGE_DIR:-$HOME/adelaine-images}"
    [[ "$seconds" =~ ^[0-9]+$ ]] && ((seconds <= 120)) || return 2
    # Manual diagnostic requires Krotoa's AP already running.
    trap 'adelaine_ctl_ble home' EXIT
    adelaine_ctl_ble hotspot
    adelaine_ctl_ble start
    sleep "$seconds"
    mkdir -p "$store"
    python3 "$SCRIPT_DIR/adelaine_ble_cmd.py" image-pull --timeout 120 --output "$store/ble-latest.jpg"
)
adelaine_banner "${1:-help}"
case "${1:-help}" in
    setup|a) setup ;;
    retrieve|latest|b) retrieve ;;
    monitor|status|x) monitor ;;
    recover|y) setup; adelaine_cmd led-off ;;
    hotspot-test) hotspot_test "${2:-75}" ;;
    disconnect) adelaine_cmd disconnect ;;
    scan|wifi-scan) adelaine_cmd scan ;;
    led) adelaine_cmd led-toggle ;;
    screen) adelaine_cmd "screen-${2:-toggle}" ;;
    grafo) adelaine_cmd grafo-connect ;;
    camera-start|camera-stop|device-status) adelaine_cmd "$1" ;;
    interval)
        [[ "${2:-}" =~ ^[0-9]{1,4}$ ]] || { echo 'Usage: adelaine.sh interval SECONDS (1–3600)' >&2; exit 2; }
        adelaine_cmd "camera-interval $2" ;;
    radio|r)
        if [[ -n "${DISPLAY:-}" && -f /opt/gpi-pad/radio_deck.py ]]; then
            exec python3 /opt/gpi-pad/radio_deck.py
        fi
        adelaine_cmd status ;;
    help|-h|--help)
        echo 'setup · retrieve · monitor · recover · radio · disconnect · scan · led'
        echo 'screen [on|off|toggle] · grafo · camera-start · camera-stop · interval SECONDS · device-status'
        echo 'A=setup B=retrieve X=monitor Y=recover; retrieval never opens a viewer.' ;;
    *) echo 'Unknown command' >&2; exit 2 ;;
esac

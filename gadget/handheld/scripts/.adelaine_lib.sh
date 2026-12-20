#!/usr/bin/env bash
# Direct SSH on the LAN; BLE control when Adelaine is offline.
adelaine_ssh() {
    local host="$1"; shift
    timeout 95 ssh -4 -F /dev/null -i "${ADELAINE_KEY:-$HOME/.ssh/id_ed25519}" \
        -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
        -o ConnectTimeout=15 -o ServerAliveInterval=10 -o ServerAliveCountMax=2 \
        "root@$host" "$@"
}
adelaine_candidate_hosts() {
    printf '%s\n' "${ADELAINE_HOST:-10.0.0.241}" 10.42.0.199
}
adelaine_resolve_host() {
    local host
    while IFS= read -r host; do
        if adelaine_ssh "$host" true </dev/null >/dev/null 2>&1; then
            printf '%s\n' "$host"
            return 0
        fi
    done < <(adelaine_candidate_hosts)
    return 1
}
adelaine_ctl_ssh() {
    local host="$1" cmd="$2"
    case "$cmd" in
        home) cmd=connect-home ;;
        hotspot) cmd=connect-hotspot ;;
        net-status|status-net) cmd=net-status ;;
    esac
    case "$cmd" in
        camera-interval\ *)
            local seconds="${cmd#camera-interval }"
            [[ "$seconds" =~ ^[0-9]{1,4}$ ]] || return 2
            adelaine_ssh "$host" /usr/local/sbin/adelaine-ctl camera-interval "$seconds" ;;
        device-status|screen-toggle|screen-on|screen-off|grafo-connect|camera-start|camera-stop)
            adelaine_ssh "$host" /usr/local/sbin/adelaine-ctl "$cmd" ;;
        connect-home|connect-hotspot|disconnect|net-status|start|status|led-toggle|led-on|led-off|ble-on|ble-off|scan)
            adelaine_ssh "$host" /usr/local/sbin/adelaine-ctl "$cmd" ;;
        *) printf 'Unknown Adelaine command\n' >&2; return 2 ;;
    esac
}
adelaine_ctl_ble() {
    python3 "$(dirname "${BASH_SOURCE[0]}")/adelaine_ble_cmd.py" "$1"
}
adelaine_cmd() {
    local host
    if host=$(adelaine_resolve_host); then
        adelaine_ctl_ssh "$host" "$1"
    else
        adelaine_ctl_ble "$1"
    fi
}
adelaine_banner() { printf '\n=== ADELAINE · %s ===\n' "$1"; }

# Read-only transfers may retry once. Never replay toggle/network commands.
# Spool stdout so a failed partial JPEG cannot contaminate a successful retry.
adelaine_ssh_read() (
    local tmp rc attempt log
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    log="${XDG_STATE_HOME:-$HOME/.local/state}/adelaine/last-ssh-error.log"
    mkdir -p "$(dirname "$log")"
    for attempt in 1 2; do
        if adelaine_ssh "$@" >"$tmp/out" 2>"$tmp/err"; then
            cat "$tmp/out"
            return 0
        else
            rc=$?
        fi
        { date -Is; printf 'SSH read failed (exit %s), attempt %s, host %s\n' "$rc" "$attempt" "$1"; cat "$tmp/err"; } >"$log"
        cat "$tmp/err" >&2
        if [[ "$attempt" == 1 && ( "$rc" == 255 || "$rc" == 124 ) ]]; then
            echo 'SSH connection interrupted; retrying this read once…' >&2
            sleep 1
        else
            printf 'Adelaine read failed (SSH exit %s). Details: %s\n' "$rc" "$log" >&2
            return 1
        fi
    done
)

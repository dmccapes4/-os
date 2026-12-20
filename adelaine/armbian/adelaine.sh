#!/bin/bash
# Workstation controls over Adelaine's Linux USB Ethernet gadget.
set -euo pipefail

usage() {
    cat <<'HELP'
Usage: adelaine.sh --usb-up
       adelaine.sh --retrieve [DIRECTORY]
       adelaine.sh --sleep-radios --all
       adelaine.sh --ssh
HELP
}

case "${1:-}" in
    --help|-h) usage; exit 0 ;;
    --usb-up|--ssh) [[ $# -eq 1 ]] || { usage >&2; exit 2; } ;;
    --retrieve) [[ $# -le 2 ]] || { usage >&2; exit 2; } ;;
    --sleep-radios) [[ $# -eq 2 && $2 == --all ]] || { usage >&2; exit 2; } ;;
    *) usage >&2; exit 2 ;;
esac

find_usb() {
    local nic
    for nic in /sys/class/net/*; do
        [[ -r $nic/address && -L $nic/device ]] || continue
        if [[ $(cat "$nic/address") == 02:ad:e1:00:00:01 ]] &&
            [[ $(readlink -f "$nic/device") == */usb*/* ]]; then
            printf '%s\n' "${nic##*/}"
            return
        fi
    done
    echo 'Adelaine USB Ethernet is missing. Connect a data cable to the port marked USB.' >&2
    return 1
}

interface=$(find_usb)
if [[ $1 == --usb-up ]]; then
    if command -v nmcli >/dev/null && systemctl is-active --quiet NetworkManager; then
        profile=$(nmcli -g 802-3-ethernet.mac-address connection show id adelaine-usb 2>/dev/null || true)
        if [[ -z $profile ]]; then
            nmcli connection add type ethernet con-name adelaine-usb \
                802-3-ethernet.mac-address 02:ad:e1:00:00:01 \
                ipv4.method manual ipv4.addresses 192.168.73.1/30 \
                ipv4.never-default yes ipv6.method disabled
        elif [[ ${profile,,} != 02:ad:e1:00:00:01 ]]; then
            echo 'The existing adelaine-usb network profile uses a different MAC address.' >&2
            exit 1
        fi
        nmcli connection up id adelaine-usb ifname "$interface"
    else
        sudo ip link set dev "$interface" up
        sudo ip address replace 192.168.73.1/30 dev "$interface"
    fi
    exit
fi

if ! ip -4 -o address show dev "$interface" | grep -F 'inet 192.168.73.1/30 ' >/dev/null; then
    echo 'Run adelaine.sh --usb-up to configure the connected USB interface.' >&2
    exit 1
fi

default_key=$HOME/.ssh/id_adelaine
if [[ ! -r $default_key ]]; then
    default_key=$HOME/.ssh/id_ed25519
fi
key=${ADELAINE_KEY:-$default_key}
ssh_args=(-F /dev/null -i "$key" -o IdentitiesOnly=yes -o ConnectTimeout=8
          -o HostKeyAlias=adelaine-usb -b 192.168.73.1 -p 2222)
host=root@192.168.73.2
case "$1" in
    --retrieve)
        destination=${2:-"${ADELAINE_IMAGE_DIR:-$HOME/adelaine-images}"}
        mkdir -p -- "$destination"
        # rsync parses the -e value itself. Pass the identity through the wrapper's environment.
        transport=$(mktemp)
        trap 'rm -f -- "$transport"' EXIT
        cat >"$transport" <<'RSYNC_SSH'
#!/bin/bash
exec ssh -F /dev/null -i "$ADELAINE_KEY" -o IdentitiesOnly=yes -o ConnectTimeout=8 \
    -o HostKeyAlias=adelaine-usb -b 192.168.73.1 -p 2222 "$@"
RSYNC_SSH
        chmod 700 "$transport"
        ADELAINE_KEY=$key rsync -rt --partial-dir=.rsync-partial -e "$transport" \
            --include='/*.jpg' --exclude='*' -- "$host:/var/lib/adelaine/images/" "$(realpath -- "$destination")/"
        ;;
    --sleep-radios)
        ssh "${ssh_args[@]}" "$host" 'rfkill block wlan && rfkill block bluetooth && rfkill list'
        ;;
    --ssh) exec ssh "${ssh_args[@]}" "$host" ;;
esac

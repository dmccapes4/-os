#!/usr/bin/env bash
# tablet-usb-nat.sh — NAT the tablet's USB CDC link out through this
# workstation's Wi-Fi. Run on the workstation; the tablet needs no change.
# Requires sudo (iptables, sysctl). Idempotent: re-running is safe.
#
# After this:
#   - tablet reaches the public internet via 10.0.0.1 → Wi-Fi
#   - `pacman -Sy && install-apps.sh` on the tablet will work
#   - this is NOT real tablet Wi-Fi; it is a routed link through the USB cable.
#     The real MediaTek Wi-Fi driver is still phase 5 (see tablet-wifi.md).
#
# Env:
#   UP=enx024f4e4e0002   # USB CDC interface facing the tablet
#   OUT=wlxe84e06724684  # outbound Wi-Fi interface on this box
#   TABLET=172.16.44.1
#   GATEWAY=172.16.44.2  # workstation IP the tablet will use as default route
#   DNS=1.1.1.1,10.0.0.1
#
# Usage:
#   sudo ./tablet-usb-nat.sh           # bring up NAT
#   sudo ./tablet-usb-nat.sh down      # tear down

set -euo pipefail

UP=${UP:-enx024f4e4e0002}
OUT=${OUT:-wlxe84e06724684}
TABLET=${TABLET:-172.16.44.1}
GATEWAY=${GATEWAY:-172.16.44.2}
DNS=${DNS:-1.1.1.1,10.0.0.1}

test "$(id -u)" = 0 || { echo 'Run with sudo.' >&2; exit 1; }

# Under `sudo`, $HOME is /root — but the SSH key and known_hosts live in the
# invoking user's home. Resolve them explicitly so the ssh leg works whether
# invoked directly or via sudo.
INVOKER=${SUDO_USER:-root}
INVOKER_HOME=$(getent passwd "$INVOKER" | cut -d: -f6)
SSH_KEY=${SSH_KEY:-$INVOKER_HOME/.ssh/id_minnakht}
SSH_KNOWN=${SSH_KNOWN:-$INVOKER_HOME/.ssh/known_hosts}

case "${1:-up}" in
    up)
        echo "Enabling IPv4 forwarding"
        sysctl -w net.ipv4.ip_forward=1 >/dev/null

        echo "Masquerading $UP -> $OUT"
        iptables -t nat -C POSTROUTING -o "$OUT" -j MASQUERADE 2>/dev/null \
            || iptables -t nat -A POSTROUTING -o "$OUT" -j MASQUERADE
        iptables -C FORWARD -i "$UP" -o "$OUT" -j ACCEPT 2>/dev/null \
            || iptables -A FORWARD -i "$UP" -o "$OUT" -j ACCEPT
        iptables -C FORWARD -i "$OUT" -o "$UP" -m state --state RELATED,ESTABLISHED -j ACCEPT 2>/dev/null \
            || iptables -A FORWARD -i "$OUT" -o "$UP" -m state --state RELATED,ESTABLISHED -j ACCEPT

        echo "Pushing default route and DNS to the tablet (as $INVOKER via $SSH_KEY)"
        # No sudo on the tablet needed when logging in as root.
        ssh -o BatchMode=yes -o UserKnownHostsFile="$SSH_KNOWN" \
            -o StrictHostKeyChecking=accept-new \
            -i "$SSH_KEY" "root@$TABLET" "
            set -e
            ip route replace default via $GATEWAY dev usb0
            printf 'nameserver %s\n' $(echo \"$DNS\" | tr , ' ') > /etc/resolv.conf
            # Verify
            getent hosts archlinuxarm.org >/dev/null && echo 'DNS: OK' || { echo 'DNS: FAILED'; exit 1; }
            curl -sfI -m 5 https://archlinuxarm.org >/dev/null && echo 'HTTPS: OK' || { echo 'HTTPS: FAILED'; exit 1; }
        "
        echo
        echo 'Tablet is now routed out via this workstation.'
        echo 'When finished: sudo '$(basename "$0")' down'
        ;;
    down)
        echo "Removing NAT rules"
        iptables -t nat -D POSTROUTING -o "$OUT" -j MASQUERADE 2>/dev/null || true
        iptables -D FORWARD -i "$UP" -o "$OUT" -j ACCEPT 2>/dev/null || true
        iptables -D FORWARD -i "$OUT" -o "$UP" -m state --state RELATED,ESTABLISHED -j ACCEPT 2>/dev/null || true
        # Leave sysctl forwarding on if other things use it; harmless.
        ssh -o BatchMode=yes -o ConnectTimeout=3 \
            -o UserKnownHostsFile="$SSH_KNOWN" \
            -i "$SSH_KEY" "root@$TABLET" \
            "ip route del default via $GATEWAY dev usb0 2>/dev/null || true; : >/etc/resolv.conf" \
            || echo '(tablet unreachable; no cleanup pushed)'
        echo 'Done.'
        ;;
    *)
        echo "Usage: $(basename "$0") [up|down]" >&2
        exit 2
        ;;
esac

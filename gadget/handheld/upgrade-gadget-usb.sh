#!/usr/bin/env bash
# Wait for Gadget on USB (ethernet gadget or ACM), then rsync + install-handheld.
# Plug a data-capable USB cable from the Pi Zero OTG port to this PC while it boots.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HANDHELD="$ROOT/gadget/handheld"
USER_NAME="${GPI_USER:-dylan}"
HOST_IP="${GPI_USB_HOST_IP:-192.168.7.1}"
PI_IP="${GPI_USB_PI_IP:-192.168.7.2}"
PUBKEY="${GPI_PUBKEY:-$HOME/.ssh/id_ed25519.pub}"

echo "Waiting for Gadget USB (ethernet gadget / ttyACM)…"
echo "  Plug DATA USB from GPi OTG → this machine (power-only cables will not enumerate)."

iface=""
serial=""
for i in $(seq 1 120); do
  for cand in /sys/class/net/usb0 /sys/class/net/enx*; do
    [[ -e "$cand" ]] || continue
    iface="$(basename "$cand")"
    break 2
  done
  for t in /dev/ttyACM* /dev/ttyUSB*; do
    [[ -e "$t" ]] || continue
    serial="$t"
    break 2
  done
  if (( i % 5 == 0 )); then
    printf '  …%ss  lsusb non-hub: %s\n' "$((i*2))" "$(lsusb 2>/dev/null | grep -viE 'hub|camera|wireless|genesys|root' || echo none)"
  fi
  sleep 2
done

if [[ -z "$iface" && -z "$serial" ]]; then
  echo "err: no USB gadget appeared in ~4 minutes" >&2
  exit 1
fi

if [[ -n "$iface" ]]; then
  echo "USB net iface=$iface — assigning $HOST_IP/24"
  sudo ip link set "$iface" up || true
  sudo ip addr flush dev "$iface" 2>/dev/null || true
  sudo ip addr add "${HOST_IP}/24" dev "$iface" 2>/dev/null || true
  echo "Probing $PI_IP …"
  for j in $(seq 1 30); do
    if ping -c1 -W1 "$PI_IP" >/dev/null 2>&1; then
      echo "reachable $PI_IP"
      break
    fi
    sleep 1
  done
  TARGET="${USER_NAME}@${PI_IP}"
else
  echo "USB serial=$serial (no ethernet gadget). Interactive console only — use Wi-Fi once SSH works."
  echo "  screen $serial 115200"
  exit 2
fi

# If pubkey auth fails, try installing pubkey via ssh with BatchMode off won't work non-interactive.
if ! ssh -o ConnectTimeout=5 -o BatchMode=yes -o StrictHostKeyChecking=accept-new "$TARGET" 'true' 2>/dev/null; then
  echo "SSH pubkey not accepted on $TARGET yet."
  if [[ -f "$PUBKEY" ]]; then
    echo "Public key to authorize on Gadget (~/.ssh/authorized_keys):"
    cat "$PUBKEY"
  fi
  echo "Once authorized: bash $HANDHELD/upgrade-gadget.sh $TARGET"
  exit 3
fi

exec bash "$HANDHELD/upgrade-gadget.sh" "$TARGET"

#!/bin/bash
# First-boot setup for Pi OS Lite on GPi CASE 2W — console / native apps, not EmulationStation.
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "sudo bash $0" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
  alsa-utils \
  rsync wget ca-certificates

# If boot/gpicase2w-config.txt is active, kernel gpio-shutdown (soc:shutdown_button@1a)
# and gpio=27=op,dh already manage GPIO 26/27 safe shutdown with 0 MB daemon overhead.
if grep -q "shutdown_button" /proc/bus/input/devices 2>/dev/null; then
  echo "Kernel gpio-shutdown active on GPIO 26; skipping userspace retroflag-safe-shutdown.service."
else
  apt-get install -y --no-install-recommends python3 python3-rpi.gpio
  install -d -m 0755 /opt/retroflag
  SCRIPT_SRC="$SCRIPT_DIR/safe-shutdown-gpi2w.py"
  [[ -f "$SCRIPT_SRC" ]] || SCRIPT_SRC=/boot/firmware/gpi/safe-shutdown-gpi2w.py
  install -m 0755 "$SCRIPT_SRC" /opt/retroflag/safe-shutdown-gpi2w.py

  cat > /etc/systemd/system/retroflag-safe-shutdown.service <<'EOF'
[Unit]
Description=RetroFlag GPi CASE 2W safe shutdown (GPIO 26)
After=local-fs.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 /opt/retroflag/safe-shutdown-gpi2w.py
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable --now retroflag-safe-shutdown.service
fi

install -d -m 0755 /opt/gpi-reader
install -d -m 0755 /var/lib/gpi-reader

cat > /etc/systemd/system/gpi-sync.service <<'EOF'
[Unit]
Description=Pull gpi-reader bundle from sync server
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
EnvironmentFile=-/etc/gpi-reader/sync.env
ExecStart=/opt/gpi-reader/sync.sh

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/gpi-sync.timer <<'EOF'
[Unit]
Description=Periodic reader sync

[Timer]
OnBootSec=2min
OnUnitActiveSec=15min

[Install]
WantedBy=timers.target
EOF

cat > /opt/gpi-reader/sync.sh <<'SYNC'
#!/bin/bash
set -euo pipefail
[[ -f /etc/gpi-reader/sync.env ]] && source /etc/gpi-reader/sync.env
: "${GPI_SYNC_URL:=}"
: "${GPI_READER_DIR:=/var/lib/gpi-reader}"
[[ -n "$GPI_SYNC_URL" ]] || exit 0
TMP=$(mktemp)
trap 'rm -f "$TMP"' EXIT
wget -q -O "$TMP" "$GPI_SYNC_URL"
install -d -m 0755 "$GPI_READER_DIR"
tar -xf "$TMP" -C "$GPI_READER_DIR"
SYNC
chmod 0755 /opt/gpi-reader/sync.sh

systemctl daemon-reload
systemctl enable --now gpi-sync.timer

echo "GPi lite stack installed: sync timer active. Reader app: ship separately (native/SDL)."
echo "Enable sync: cp sync.env.example to /etc/gpi-reader/sync.env"

#!/usr/bin/env bash
# Run from the workstation: installs image_gateway on herrij (requires sudo there).
set -euo pipefail
HOST="${HERRIJ_HOST:-herrij.local}"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
REMOTE_DIR=/usr/local/lib/herrij-image
TOKEN_PATH=/home/dylan/.config/herrij-image/token

ssh "dylan@$HOST" 'test "$(hostname)" = herrij'
ssh "dylan@$HOST" "mkdir -p ~/.config/herrij-image"
if ! ssh "dylan@$HOST" "test -s $TOKEN_PATH"; then
  ssh "dylan@$HOST" "umask 077 && openssl rand -hex 32 > $TOKEN_PATH"
fi

rsync -az --delete \
  "$SRC/server.py" \
  "dylan@$HOST:/tmp/herrij-image-server.py"
rsync -az \
  "$SRC/systemd/herrij-image.service" \
  "$SRC/tools/mount_backup.sh" \
  "dylan@$HOST:/tmp/"

ssh -tt "dylan@$HOST" "sudo bash -s" <<'EOS'
set -euo pipefail
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ffmpeg
install -d -m755 /usr/local/lib/herrij-image
install -m755 /tmp/herrij-image-server.py /usr/local/lib/herrij-image/server.py
install -m644 /tmp/herrij-image.service /etc/systemd/system/herrij-image.service
install -m755 /tmp/mount_backup.sh /usr/local/lib/herrij-image/mount_backup.sh
rm -f /tmp/herrij-image-server.py /tmp/herrij-image.service /tmp/mount_backup.sh
/usr/local/lib/herrij-image/mount_backup.sh
systemctl daemon-reload
systemctl enable --now herrij-image.service
systemctl restart herrij-image.service
systemctl --no-pager --full status herrij-image.service | sed -n '1,12p'
ss -tlnp | grep ':8333' || true
EOS

echo "Token (Bearer) on herrij:"
ssh "dylan@$HOST" "cat $TOKEN_PATH"
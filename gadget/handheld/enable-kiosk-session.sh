#!/usr/bin/env bash
# Enable the Gadget launcher on the physical tty without changing privilege or
# network policy. Run on Gadget as: sudo bash enable-kiosk-session.sh dylan
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Usage: sudo bash $0 [target_user]" >&2
  exit 1
fi

TARGET_USER="${1:-dylan}"
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
if [[ -z "$TARGET_HOME" || ! -d "$TARGET_HOME" ]]; then
  echo "Target user '$TARGET_USER' home directory not found." >&2
  exit 1
fi

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP="/var/backups/gadget-kiosk-pre-$STAMP"
install -d -m 700 "$BACKUP"

DROPIN_DIR=/etc/systemd/system/getty@tty1.service.d
DROPIN="$DROPIN_DIR/autologin.conf"
PROFILE="$TARGET_HOME/.bash_profile"
[[ -e "$DROPIN" ]] && cp -a "$DROPIN" "$BACKUP/autologin.conf"
[[ -e "$PROFILE" ]] && cp -a "$PROFILE" "$BACKUP/bash_profile"

install -d -m 0755 "$DROPIN_DIR"
cat >"$DROPIN" <<EOF
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin ${TARGET_USER} --noclear %I \$TERM
EOF
chmod 0644 "$DROPIN"

touch "$PROFILE"
if ! grep -q 'gadget-kiosk-autostart' "$PROFILE"; then
  cat >>"$PROFILE" <<'EOF'

# gadget-kiosk-autostart: launch the handheld UI only on the physical tty1.
if [[ -z "${DISPLAY:-}" && "$(tty 2>/dev/null)" == "/dev/tty1" ]]; then
  export LANG=en_US.UTF-8
  exec startx -- -nocursor >/tmp/gpi-startx.log 2>&1
fi
EOF
fi
chown "$TARGET_USER:$TARGET_USER" "$PROFILE"

systemctl daemon-reload
systemctl restart getty@tty1.service
printf 'Gadget kiosk session enabled for %s; backup=%s\n' "$TARGET_USER" "$BACKUP"

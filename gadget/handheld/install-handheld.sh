#!/bin/bash
# Deploy English X11 Boot + Launcher + Koine Greek Reader + ddgr/w3m stack on GPi Case 2W.
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Usage: sudo bash $0 [target_user]" >&2
  exit 1
fi

TARGET_USER="${1:-${SUDO_USER:-dylan}}"
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
if [[ -z "$TARGET_HOME" || ! -d "$TARGET_HOME" ]]; then
  echo "Target user '$TARGET_USER' home directory not found." >&2
  exit 1
fi

HANDHELD_SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# 1. Ensure US English UTF-8 locale (en_US.UTF-8) for X11 and all handheld apps
if ! locale -a 2>/dev/null | grep -qi '^en_us\.utf-\?8$'; then
  sed -i 's/^# *\(en_US\.UTF-8 UTF-8\)/\1/' /etc/locale.gen
  locale-gen en_US.UTF-8
fi
update-locale LANG=en_US.UTF-8 LC_MESSAGES=en_US.UTF-8

# 2. Ensure minimal X11, Pygame, Greek fonts, espeak-ng, mpv, and ddgr/w3m are installed
export DEBIAN_FRONTEND=noninteractive
apt-get install -y --no-install-recommends \
  python3-pygame python3-requests python3-evdev python3-bleak \
  fonts-dejavu-core fonts-dejavu-extra fonts-noto-core \
  alsa-utils espeak-ng mpg123 mpv \
  ddgr w3m tmux xclip \
  xserver-xorg-core xserver-xorg-input-libinput x11-xserver-utils x11-xkb-utils xinit openbox xterm

# 3. Enable /dev/uinput for 'input' group (used by xterm_gamepad.py in ddgr/w3m)
echo "uinput" > /etc/modules-load.d/gpi-uinput.conf
cat > /etc/udev/rules.d/99-gpi-uinput.rules <<'EOF'
KERNEL=="uinput", MODE="0660", GROUP="input", OPTIONS+="static_node=uinput"
EOF
modprobe uinput || true
udevadm control --reload-rules && udevadm trigger --sysname-match=uinput || true
chgrp input /dev/uinput 2>/dev/null || true
chmod 0660 /dev/uinput 2>/dev/null || true

# Ensure target user can access uinput, BlueZ peripheral management, and passwordless root (sudo + su)
usermod -aG input,netdev,sudo,adm "$TARGET_USER" 2>/dev/null || true
if getent group bluetooth >/dev/null 2>&1; then
  usermod -aG bluetooth "$TARGET_USER" 2>/dev/null || true
fi
SUDO_DROPIN="/etc/sudoers.d/90-${TARGET_USER}-root"
printf "%s ALL=(ALL:ALL) NOPASSWD: ALL\n" "$TARGET_USER" > "${SUDO_DROPIN}.tmp"
chmod 0440 "${SUDO_DROPIN}.tmp"
if visudo -cf "${SUDO_DROPIN}.tmp" >/dev/null 2>&1; then
  mv -f "${SUDO_DROPIN}.tmp" "$SUDO_DROPIN"
else
  rm -f "${SUDO_DROPIN}.tmp"
fi
if [[ -f /etc/pam.d/su ]] && ! grep -Eq '^[[:space:]]*auth[[:space:]]+sufficient[[:space:]]+pam_wheel\.so[[:space:]]+trust[[:space:]]+group=sudo' /etc/pam.d/su; then
  sed -i '/pam_rootok\.so/a auth       sufficient pam_wheel.so trust group=sudo' /etc/pam.d/su
fi

# 4. Install /opt/gpi-menu, /opt/gpi-reader, /opt/gpi-video, /opt/gpi-pad
install -d -m 0755 /opt/gpi-menu/apps /opt/gpi-reader/rules /opt/gpi-video /opt/gpi-pad
install -m 0755 "$HANDHELD_SRC/menu/launcher.py" /opt/gpi-menu/launcher.py
install -m 0644 "$HANDHELD_SRC/menu/wifi_nm.py" /opt/gpi-menu/wifi_nm.py
install -m 0644 "$HANDHELD_SRC/menu/system_ops.py" /opt/gpi-menu/system_ops.py
rm -f /opt/gpi-menu/apps/*.json
install -m 0644 "$HANDHELD_SRC/menu/apps/"*.json /opt/gpi-menu/apps/

install -m 0755 "$HANDHELD_SRC/video/main.py" /opt/gpi-video/main.py
install -d -m 0755 -o "$TARGET_USER" -g "$TARGET_USER" /var/lib/gpi-video /var/lib/gpi-video/downloads
chown -R "$TARGET_USER:$TARGET_USER" /var/lib/gpi-video

install -m 0755 "$HANDHELD_SRC/reader/main.py" /opt/gpi-reader/main.py
install -m 0644 \
  "$HANDHELD_SRC/reader/morphology.py" \
  "$HANDHELD_SRC/reader/lattice.py" \
  "$HANDHELD_SRC/reader/audio.py" \
  "$HANDHELD_SRC/reader/logeion_sync.py" \
  "$HANDHELD_SRC/reader/ggsd_sync.py" \
  "$HANDHELD_SRC/reader/sync_client.py" \
  /opt/gpi-reader/

if [[ -d "$HANDHELD_SRC/rules" ]]; then
  install -m 0644 "$HANDHELD_SRC/rules/"*.jsonl /opt/gpi-reader/rules/
elif [[ -d "$HANDHELD_SRC/../../ottentos/editor/rules" ]]; then
  install -m 0644 "$HANDHELD_SRC/../../ottentos/editor/rules/"*.jsonl /opt/gpi-reader/rules/
fi

install -m 0644 "$HANDHELD_SRC/pad/clipboard_io.py" /opt/gpi-pad/clipboard_io.py
install -m 0644 "$HANDHELD_SRC/pad/tmux.conf" /opt/gpi-pad/tmux.conf
install -m 0755 "$HANDHELD_SRC/pad/osk_popup.py" /opt/gpi-pad/osk_popup.py
install -m 0644 "$HANDHELD_SRC/pad/script_makefile.py" /opt/gpi-pad/script_makefile.py
install -m 0755 "$HANDHELD_SRC/pad/script_deck.py" /opt/gpi-pad/script_deck.py
install -m 0755 "$HANDHELD_SRC/pad/radio_deck.py" /opt/gpi-pad/radio_deck.py
install -m 0755 "$HANDHELD_SRC/pad/gpi_video.py" /opt/gpi-pad/gpi_video.py
ln -sfn /opt/gpi-pad/gpi_video.py /usr/local/bin/gpi-video
install -m 0755 "$HANDHELD_SRC/pad/xterm_gamepad.py" /opt/gpi-pad/xterm_gamepad.py
install -m 0755 "$HANDHELD_SRC/pad/ddgr_session.sh" /opt/gpi-pad/ddgr_session.sh
install -m 0755 "$HANDHELD_SRC/pad/terminal_session.sh" /opt/gpi-pad/terminal_session.sh

# 4b. Seed /scripts + Makefile for Terminal [A,B,X,Y,R,L] Script Deck (owned by TARGET_USER, chmod +x)
install -d -m 0755 -o "$TARGET_USER" -g "$TARGET_USER" /scripts
if [[ -d "$HANDHELD_SRC/scripts" ]]; then
  for sf in "$HANDHELD_SRC/scripts/"*; do
    [[ -f "$sf" ]] || continue
    base="$(basename "$sf")"
    if [[ "$base" == "Makefile" ]]; then
      # Prefer repo Makefile so Adelaine face-button presets ship on upgrade.
      install -m 0644 -o "$TARGET_USER" -g "$TARGET_USER" "$sf" /scripts/Makefile
    else
      install -m 0755 -o "$TARGET_USER" -g "$TARGET_USER" "$sf" "/scripts/$base"
    fi
  done
  # Hidden shared helper (skipped by Script Deck discovery).
  if [[ -f "$HANDHELD_SRC/scripts/.adelaine_lib.sh" ]]; then
    install -m 0644 -o "$TARGET_USER" -g "$TARGET_USER" \
      "$HANDHELD_SRC/scripts/.adelaine_lib.sh" /scripts/.adelaine_lib.sh
  fi
fi
find /scripts -maxdepth 1 -type f ! -name Makefile ! -name '.*' -exec chmod 0755 {} +
python3 - <<'PY' || true
import sys
sys.path.insert(0, "/opt/gpi-pad")
from script_makefile import sync_makefile
entries, current = sync_makefile()
targets = {t for t, _ in entries}
# Adelaine quick commands (Gadget owns control). Radio is Script Deck Start / System menu.
wanted = {
    "A": "adelaine_setup",
    "B": "adelaine_retrieve",
    "X": "adelaine_monitor",
    "Y": "adelaine_recover",
}
changed = False
for slot, target in wanted.items():
    if target in targets and current.get(slot) != target:
        current[slot] = target
        changed = True
if changed:
    sync_makefile(bindings_override=current)
PY
chown -R "$TARGET_USER:$TARGET_USER" /scripts
ln -sfn /scripts "$TARGET_HOME/scripts"
chown -h "$TARGET_USER:$TARGET_USER" "$TARGET_HOME/scripts"

# 5. Seed /var/lib/gpi-reader/ corpus & lexicon (writable by TARGET_USER for bookmarks/Study Feed)
install -d -m 0755 -o "$TARGET_USER" -g "$TARGET_USER" /var/lib/gpi-reader /var/lib/gpi-reader/texts /var/lib/gpi-reader/audio /var/lib/gpi-reader/notes
if [[ -d "$HANDHELD_SRC/seed_data" ]]; then
  cp -rf "$HANDHELD_SRC/seed_data/." /var/lib/gpi-reader/
fi
chown -R "$TARGET_USER:$TARGET_USER" /var/lib/gpi-reader

# 6. Configure borderless maximized Openbox + English .xinitrc + tty1 auto-startx
install -d -m 0755 -o "$TARGET_USER" -g "$TARGET_USER" "$TARGET_HOME/.config/openbox"
install -m 0644 -o "$TARGET_USER" -g "$TARGET_USER" \
  "$HANDHELD_SRC/openbox/rc.xml" "$TARGET_HOME/.config/openbox/rc.xml"

cat > "$TARGET_HOME/.xinitrc" <<'EOF'
#!/bin/sh
export LANG=en_US.UTF-8
export LC_ALL=en_US.UTF-8
setxkbmap -layout us 2>/dev/null || true
xset s off 2>/dev/null || true
xset s noblank 2>/dev/null || true
xset -dpms 2>/dev/null || true

openbox --config-file "$HOME/.config/openbox/rc.xml" &
exec /usr/bin/python3 /opt/gpi-menu/launcher.py
EOF
chmod 0755 "$TARGET_HOME/.xinitrc"

# Add tty1 auto-startx guard to .bash_profile (idempotent, never affects SSH sessions)
TOUCH_PROFILE="$TARGET_HOME/.bash_profile"
if [[ ! -f "$TOUCH_PROFILE" ]]; then
  cat > "$TOUCH_PROFILE" <<'EOF'
[[ -f ~/.bashrc ]] && . ~/.bashrc
EOF
fi
if ! grep -q "gpi-x11-autostart" "$TOUCH_PROFILE"; then
  cat >> "$TOUCH_PROFILE" <<'EOF'

# gpi-x11-autostart: launch English X11 handheld UI automatically on physical screen (tty1)
if [[ -z "${DISPLAY:-}" && "$(tty 2>/dev/null)" == "/dev/tty1" ]]; then
  export LANG=en_US.UTF-8
  exec startx -- -nocursor >/tmp/gpi-startx.log 2>&1
fi
EOF
fi
chown -R "$TARGET_USER:$TARGET_USER" "$TARGET_HOME/.config" "$TARGET_HOME/.xinitrc" "$TOUCH_PROFILE"

# 7. Enable systemd getty@tty1 auto-login and start the X11 handheld UI immediately
install -d -m 0755 /etc/systemd/system/getty@tty1.service.d
cat > /etc/systemd/system/getty@tty1.service.d/autologin.conf <<EOF
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin ${TARGET_USER} --noclear %I \$TERM
EOF

systemctl daemon-reload
systemctl stop getty@tty1.service || true
sleep 1.5
rm -f "$TARGET_HOME/.Xauthority" /tmp/serverauth.* 2>/dev/null || true
systemctl start getty@tty1.service

# 8. Bluetooth on at boot (leave NetworkManager Wi-Fi profiles alone)
systemctl enable --now bluetooth.service
rfkill unblock bluetooth wifi
install -d -m 0755 /etc/systemd/system
cat > /etc/systemd/system/gpi-bluetooth-boot.service <<'EOF'
[Unit]
Description=GPi — Bluetooth on at boot
After=bluetooth.service
Wants=bluetooth.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/sbin/rfkill unblock bluetooth wifi
ExecStart=/usr/bin/bluetoothctl power on
ExecStart=/usr/bin/bluetoothctl pairable on
ExecStart=/usr/bin/bluetoothctl discoverable on

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now gpi-bluetooth-boot.service

echo "Handheld English X11 stack deployed and started on tty1 for user '${TARGET_USER}'."

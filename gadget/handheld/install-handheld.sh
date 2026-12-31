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
  python3-pygame python3-tk python3-requests python3-evdev python3-bleak \
  fonts-dejavu-core fonts-dejavu-extra fonts-noto-core \
  alsa-utils espeak-ng mpg123 mpv ffmpeg \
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

# Ensure target user can access uinput and BlueZ peripheral management.
# Authentication and privilege policy are deliberately left to the base image.
usermod -aG input,netdev,sudo,adm "$TARGET_USER" 2>/dev/null || true
if getent group bluetooth >/dev/null 2>&1; then
  usermod -aG bluetooth "$TARGET_USER" 2>/dev/null || true
fi

# 4. Install /opt/gpi-menu, /opt/gpi-reader, /opt/gpi-video, /opt/gpi-pad
install -d -m 0755 /opt/gpi-menu/apps /opt/gpi-reader/rules /opt/gpi-video /opt/gpi-pad
install -m 0755 "$HANDHELD_SRC/menu/launcher.py" /opt/gpi-menu/launcher.py
install -m 0755 "$HANDHELD_SRC/menu/adelaine_photos.py" /opt/gpi-menu/adelaine_photos.py
install -m 0755 "$HANDHELD_SRC/menu/adelaine_terminal.py" /opt/gpi-menu/adelaine_terminal.py
install -m 0644 "$HANDHELD_SRC/menu/adelaine_link.py" /opt/gpi-menu/adelaine_link.py
install -m 0644 "$HANDHELD_SRC/menu/adelaine_le.py" /opt/gpi-menu/adelaine_le.py
install -m 0644 "$HANDHELD_SRC/menu/gadget_gamepad.py" /opt/gpi-menu/gadget_gamepad.py
install -Dm 0644 "$HANDHELD_SRC/menu/adelaine.desktop" /usr/local/share/applications/adelaine.desktop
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

# 4a. Install shared fleet helpers (make_targets.py is used by the pad menu and
#     by `make categories`). Sourced from fleet/common via upgrade-gadget.sh.
MAKE_TARGETS_SRC=""
for cand in \
    "$HANDHELD_SRC/../../fleet/common/make_targets.py" \
    "$HANDHELD_SRC/../common/make_targets.py"; do
    if [[ -f "$cand" ]]; then MAKE_TARGETS_SRC="$cand"; break; fi
done
if [[ -n "$MAKE_TARGETS_SRC" ]]; then
    install -D -m 0755 "$MAKE_TARGETS_SRC" /usr/local/lib/fleet/make_targets.py
fi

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

# 6. Install the app's Openbox defaults without taking ownership of the user's
# display/session startup files.  The base image remains responsible for X11,
# getty, autologin, and session policy.
install -d -m 0755 -o "$TARGET_USER" -g "$TARGET_USER" "$TARGET_HOME/.config/openbox"
install -m 0644 -o "$TARGET_USER" -g "$TARGET_USER" \
  "$HANDHELD_SRC/openbox/rc.xml" "$TARGET_HOME/.config/openbox/rc.xml"
# 7. Bluetooth on at boot (leave NetworkManager Wi-Fi profiles alone)
systemctl enable --now bluetooth.service
rfkill unblock bluetooth
install -d -m 0755 /etc/systemd/system
cat > /etc/systemd/system/gpi-bluetooth-boot.service <<'EOF'
[Unit]
Description=GPi — Bluetooth on at boot
After=bluetooth.service
Wants=bluetooth.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/sbin/rfkill unblock bluetooth
ExecStart=/usr/bin/bluetoothctl power on
ExecStart=/usr/bin/bluetoothctl pairable on
ExecStart=/usr/bin/bluetoothctl discoverable on

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now gpi-bluetooth-boot.service

bash "$HANDHELD_SRC/install-field-recovery.sh"

echo "Handheld application stack deployed for user '${TARGET_USER}'; existing session policy was preserved."

#!/bin/sh
# Idempotent installation of the native display service. Never erases storage.
set -eu
if [ "$#" -ne 1 ]; then echo "Usage: $0 COMPILED_ARM64_DRM_SCREEN" >&2; exit 2; fi
test "$(uname -m)" = aarch64
grep -qx ID=archarm /etc/os-release
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
install -D -m 755 "$1" /usr/local/lib/onn-bootstrap/drm-screen
install -D -m 755 "$source_dir/start-screen.sh" /usr/local/lib/onn-bootstrap/start-screen.sh
install -D -m 644 "$source_dir/onn-linux-screen.service" /etc/systemd/system/onn-linux-screen.service
install -D -m 644 "$source_dir/50-onn-block-discovery.conf" /etc/systemd/system/systemd-udev-trigger.service.d/50-onn-block-discovery.conf
systemctl daemon-reload
systemctl enable --now onn-linux-screen.service

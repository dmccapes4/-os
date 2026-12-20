#!/bin/sh
# Run from the staged adelaine source directory on the Pi as root.
set -eu
test "$(id -u)" = 0
test "$(hostname)" = adelaine
grep -q 'Raspberry Pi Zero 2 W' /proc/device-tree/model
command -v ffmpeg >/dev/null
python3 -c 'import csv,datetime,fcntl,json,pathlib,shutil,subprocess,threading'
getent group recordings >/dev/null || groupadd --system recordings
if ! id recorder >/dev/null 2>&1; then
    useradd --system --gid recordings --groups video --no-create-home \
      --home-dir /var/lib/adelaine-camera --shell /usr/sbin/nologin recorder
fi
test "$(id -gn recorder)" = recordings
if ! id camera >/dev/null 2>&1; then
    useradd --system --gid recordings --create-home --home-dir /home/camera --shell /bin/bash camera
fi
test "$(id -gn camera)" = recordings
install -d -o recorder -g recordings -m 750 /var/lib/adelaine-camera
install -d -o root -g root -m 755 /usr/local/lib/adelaine-camera
install -m 644 tools/record.py /usr/local/lib/adelaine-camera/record.py
if test ! -e /etc/adelaine-camera.json; then
    install -m 644 config/camera.json /etc/adelaine-camera.json
fi
install -m 644 systemd/adelaine-camera.service /etc/systemd/system/adelaine-camera.service
install -d -o camera -g recordings -m 700 /home/camera/.ssh
systemctl daemon-reload
systemd-analyze verify /etc/systemd/system/adelaine-camera.service
systemctl enable --now adelaine-camera.service

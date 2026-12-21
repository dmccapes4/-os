#!/bin/sh
# Reproducible SD app setup. Routine changes do not rebuild boot images.
set -eu
test "$(id -u)" -eq 0 || { echo 'Run as root on Minnakht' >&2; exit 1; }
test "$(uname -m)" = aarch64
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
packages_requested=0
enable_requested=0
for option in "$@"; do
    case "$option" in
        --packages) packages_requested=1 ;;
        --enable) enable_requested=1 ;;
        *) echo 'Usage: startup.sh [--packages] [--enable]' >&2; exit 2 ;;
    esac
done
if [ "$packages_requested" = 1 ]; then
    # A full Arch upgrade avoids unsupported partial package upgrades.
    packages=$(sed 's/#.*//' "$source_dir/packages.txt" | tr '\n' ' ')
    pacman -Syu --needed $packages
fi
for binary in busybox radio-init mtdaemon stp-hci-bridge; do
    test -x "/usr/local/libexec/minnakht/$binary" || {
        echo "Missing hardware bring-up binary: $binary; see README" >&2; exit 1;
    }
done
test -d /usr/local/share/onn-hardware/vendor-dlkm
id dylan
install -d /opt/minnakht /usr/local/lib/onn-bootstrap /etc/X11/xorg.conf.d /etc/udev/rules.d
install -d /etc/systemd/journald.conf.d
printf '[Journal]\nStorage=persistent\nSystemMaxUse=64M\n' > /etc/systemd/journald.conf.d/minnakht.conf
install -d -o root -g systemd-journal -m 2755 /var/log/journal
if [ "$source_dir" != /opt/minnakht ]; then
    for file in "$source_dir"/*.py "$source_dir"/*.sh "$source_dir"/*.json \
                "$source_dir"/*.xml "$source_dir"/*.txt "$source_dir"/Makefile "$source_dir"/README.md; do
        test -f "$file" && install -m 644 "$file" /opt/minnakht/
    done
fi
chmod 755 /opt/minnakht/*.sh
install -m 755 "$source_dir/load-vendor-module.sh" /usr/local/lib/onn-bootstrap/
install -m 644 "$source_dir/xorg.conf" /etc/X11/xorg.conf.d/20-minnakht.conf
install -m 644 "$source_dir/71-minnakht-seat.rules" /etc/udev/rules.d/
install -m 644 "$source_dir/mdev.conf" /etc/mdev.conf
for unit in "$source_dir"/*.service; do install -m 644 "$unit" /etc/systemd/system/; done
install -d -o dylan -g dylan -m 700 /home/dylan/.config/openbox /home/dylan/.local/share
python3 -m venv --system-site-packages --without-pip /home/dylan/.local/share/minnakht-venv
chown -R dylan:dylan /home/dylan/.local/share/minnakht-venv
install -o dylan -g dylan -m 644 "$source_dir/menu.xml" /home/dylan/.config/openbox/menu.xml
test -f /home/dylan/.config/openbox/rc.xml || \
    install -o dylan -g dylan -m 644 /etc/xdg/openbox/rc.xml /home/dylan/.config/openbox/rc.xml
python3 - <<'PY'
from pathlib import Path
import xml.etree.ElementTree as ET
path=Path('/home/dylan/.config/openbox/rc.xml')
ns='http://openbox.org/3.4/rc'
ET.register_namespace('',ns)
tree=ET.parse(path); root=tree.getroot(); applications=root.find('{'+ns+'}applications')
if applications is None: applications=ET.SubElement(root,'{'+ns+'}applications')
if not any(a.get('class')=='XTerm' for a in applications):
 app=ET.SubElement(applications,'{'+ns+'}application',{'class':'XTerm'})
 ET.SubElement(app,'{'+ns+'}maximized').text='yes'
tree.write(path,encoding='utf-8',xml_declaration=True)
PY
for path in /srv/storage/dylan /srv/extra/dylan; do install -d -o dylan -g dylan -m 750 "$path"; done
systemctl daemon-reload
if [ "$enable_requested" = 1 ]; then
    systemctl disable onn-linux-screen.service
    for name in minnakht-devices minnakht-bluetooth-transport minnakht-x11 minnakht-desktop minnakht-terminal; do
        systemctl enable "/etc/systemd/system/$name.service"
    done
    systemctl enable bluetooth
    systemctl set-default graphical.target
    echo 'App startup enabled for the next boot; make help lists utility scripts.'
else
    echo 'Files installed; current boot services unchanged. --enable opts into app startup after hardware qualification.'
fi

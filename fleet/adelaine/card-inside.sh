#!/bin/bash
# Runs inside Adelaine's root filesystem, on its card or on a rehearsal copy.
# Adds Bluetooth, blessh, Python and Wi-Fi from /run/setup. Needs no network. Safe to repeat.
set -euo pipefail
umask 022
export DEBIAN_FRONTEND=noninteractive PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8
# dpkg does not order pre-dependencies, so Python's base goes in first.
cd /run/setup
dpkg --install libpython3.13-minimal_*.deb python3.13-minimal_*.deb
dpkg --install python3-minimal_*.deb
dpkg --install --skip-same-version ./*.deb
test -z "$(dpkg --audit)"

# The flag by which dietpi-config knows Bluetooth is off.
rm -f /etc/modprobe.d/dietpi-disable_bluetooth.conf

# BLE logins: listed keys only, never passwords. Network SSH is not changed.
install -d -m 755 /etc/fleet/authorized_keys
install -m 644 /run/setup/authorized_keys /etc/fleet/authorized_keys/root
install -m 644 /run/setup/sshd_config /etc/blessh/sshd_config
echo 'BLESSH_ARGS="--name wifi-extender-a17 --max-sessions 4"' > /etc/default/blessh
mkdir -p /run/sshd
/usr/sbin/sshd -t -f /etc/blessh/sshd_config

# Wi-Fi: on from boot. It joins a saved network whenever one is in range.
sed -i '/^dtoverlay=disable-wifi$/d' /boot/firmware/config.txt
rm -f /etc/modprobe.d/dietpi-disable_wifi.conf
install -m 755 /run/setup/fleet-wifi /usr/local/bin/fleet-wifi
cat > /etc/network/interfaces.d/wlan0.conf <<'END'
# wpa_supplicant keeps looking for saved networks; DHCP follows the association.
# fleet-wlan0.service starts it when the radio appears.
iface wlan0 inet manual
    wpa-roam /etc/wpa_supplicant/wpa_supplicant.conf

iface default inet dhcp
END
# Not allow-hotplug: that also waits for systemd to list the device, which it never
# did in the rehearsal VM. This replaces the first version's rule, which kept Wi-Fi off.
cat > /etc/systemd/system/fleet-wlan0.service <<'END'
[Unit]
Description=Join saved Wi-Fi networks when in range
After=local-fs.target networking.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/ifup --force wlan0
ExecStop=/usr/sbin/ifdown --force wlan0
END
cat > /etc/udev/rules.d/90-fleet-radios.rules <<'END'
ACTION=="add", SUBSYSTEM=="net", KERNEL=="wlan0", RUN+="/usr/bin/systemctl --no-block start fleet-wlan0.service"
END
# It would restore the radios as they were at power-off, perhaps with Wi-Fi off.
systemctl mask systemd-rfkill.service systemd-rfkill.socket
# The same keys work for scp over Wi-Fi.
echo 'AuthorizedKeysFile .ssh/authorized_keys /etc/fleet/authorized_keys/%u' > /etc/ssh/sshd_config.d/fleet.conf
/usr/sbin/sshd -t

systemctl enable bluetooth.service blessh-session.socket blessh-server.service
/usr/bin/blessh --version

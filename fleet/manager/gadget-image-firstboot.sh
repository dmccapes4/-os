#!/bin/bash
# Runs on Gadget, never on the build workstation.
set -euo pipefail
exec > >(tee -a /var/log/gadget-image-setup.log) 2>&1
test "$(getconf LONG_BIT)" = 64
test "$(id -u)" = 0
root=/opt/gadget-build
id kali
usermod --shell /bin/bash kali
# Cloud-init/Imager may regenerate host keys. Restore this image's unique,
# pre-enrolled key after cloud-final so its published pin remains correct.
install -m 600 "$root/ssh_host_ed25519_key" /etc/ssh/ssh_host_ed25519_key
install -m 644 "$root/ssh_host_ed25519_key.pub" /etc/ssh/ssh_host_ed25519_key.pub
install -d -o kali -g kali -m 700 /home/kali/.ssh
install -o kali -g kali -m 600 "$root/operator.pub" /home/kali/.ssh/authorized_keys
install -d /etc/ssh/sshd_config.d
printf 'HostKey /etc/ssh/ssh_host_ed25519_key\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n' > /etc/ssh/sshd_config.d/00-gadget-image.conf
/usr/sbin/sshd -t
systemctl enable --now ssh.service
systemctl reload ssh.service
hostnamectl set-hostname gadget
# The approved console controller sequence remains the local PAM password.
printf 'kali:up,down,up,down,b,b,a\n' | chpasswd
if ! command -v gcc >/dev/null || ! command -v make >/dev/null || ! command -v dialog >/dev/null || ! command -v tmux >/dev/null; then
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends build-essential dialog tmux python3-venv bluez openssh-server alsa-utils
fi
bluetoothctl power on
cd "$root/blessh-device/gadget/source/fleet/blessh"
if ! test -f /opt/fleet-blessh/prepared.json; then
    python3 target.py prepare
fi
python3 target.py activate
make -C "$root/source/gadget/kali" install
cat > /etc/sudoers.d/gadget-console <<'SUDOERS'
kali ALL=(root) NOPASSWD: /usr/local/bin/gadget-wifi scan, /usr/local/bin/gadget-wifi join, /usr/local/bin/gadget-grafo connect, /usr/bin/systemctl poweroff, /usr/bin/systemctl reboot, /usr/bin/systemctl kill --kill-whom=main --signal=SIGUSR1 gadget-keyboard.service, /usr/bin/journalctl -b -p warning --no-pager
SUDOERS
chmod 440 /etc/sudoers.d/gadget-console
visudo -cf /etc/sudoers.d/gadget-console
systemctl set-default multi-user.target
# Install the recovery tool without pygame or another desktop on the handheld.
runuser -u kali -- sh "$root/source/fleet/manager/install.sh" gadget
if test -f "$root/adelaine-maintenance-key"; then
    install -o kali -g kali -m 600 "$root/adelaine-maintenance-key" /home/kali/.ssh/id_adelaine_menu
    python3 - <<'PY'
import json
from pathlib import Path
p=Path('/home/kali/.config/fleet-manager/devices.json')
data=json.loads(p.read_text())
data['devices']['adelaine'].update(identity_file='/home/kali/.ssh/id_adelaine_menu',
                                  known_hosts_file='/etc/fleet/known_hosts',host_key_alias='fleet-adelaine')
p.write_text(json.dumps(data,indent=2)+'\n')
PY
fi
install -d -o kali -g kali -m 700 /home/kali/.local/share/fleet-manager/bundles
install -o kali -g kali -m 600 "$root"/recovery-bundles/*.tar.gz /home/kali/.local/share/fleet-manager/bundles/
python3 target.py retire
install -d /var/lib/gadget-image
touch /var/lib/gadget-image/setup-complete
echo 'Gadget ARM64 setup complete. Controller and framebuffer still need physical verification.'
systemctl try-restart getty@tty1.service

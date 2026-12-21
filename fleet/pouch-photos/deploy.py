#!/usr/bin/env python3
"""Source-only deployment over verified USB SSH; preserve modem/APN settings."""
import io
import json
from pathlib import Path
import subprocess
import tarfile
import time

ROOT = Path(__file__).resolve().parents[2]
SSH = ['ssh', '-i', str(Path.home()/'.ssh/kangaroo-reef'), '-o', 'IdentityAgent=none',
       '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
       '-o', 'ConnectTimeout=5', 'root@172.16.42.1']

def remote(command, data=None):
    return subprocess.run(SSH+[command], input=data, check=True)

def main():
    remote('test "$(hostname)" = kangaroo-pouch')
    remote('test "$(date +%s)" -gt 1577836800 || date -u -s @' + str(int(time.time())))
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as archive:
        for name in ('fleet/pouch-photos/Makefile', 'fleet/pouch-photos/pouch-photos',
                     'fleet/pouch-photos/commands.mk', 'fleet/pouch-photos/configure-bluetooth.py',
                     'fleet/pouch-photos/pouch-adelaine', 'fleet/pouch-photos/pouch-photos.service',
                     'gadget/kali/gadget-adelaine', 'gadget/handheld/scripts/adelaine_le.py',
                     'gadget/handheld/scripts/adelaine_bluez.py', 'krotoa/photo_service/requests_queue.py'):
            archive.add(ROOT/name, arcname=name)
    remote('install -d /opt/pouch-photos-source; tar -xzf - -C /opt/pouch-photos-source; make -C /opt/pouch-photos-source/fleet/pouch-photos install', buffer.getvalue())
    # These tokens never enter Git, argv, deployment output or shell history.
    token = (Path.home()/'.config/krotoa-photos/token').read_bytes()
    remote('install -d -o kangaroo -g kangaroo -m 700 /home/kangaroo/.config/pouch-photos; umask 077; cat > /home/kangaroo/.config/pouch-photos/token; chown kangaroo:kangaroo /home/kangaroo/.config/pouch-photos/token', token)
    config = {'url':'https://krotoa.dylanmccapes.systems', 'address':'B8:27:EB:0B:38:78',
              'token_file':'/home/kangaroo/.config/pouch-photos/token'}
    remote('cat > /etc/pouch-photos/config.json; chmod 644 /etc/pouch-photos/config.json', json.dumps(config).encode())
    remote('''for target in /root/Makefile /home/kangaroo/Makefile; do
test -f "$target" || continue
if ! grep -Fq '/opt/pouch-photos-source/fleet/pouch-photos/commands.mk' "$target"; then
    printf '\\ninclude /opt/pouch-photos-source/fleet/pouch-photos/commands.mk\\n' >> "$target"
fi
done''')
    remote('systemctl enable --now pouch-photos.service; systemctl --no-pager status pouch-photos.service')

if __name__ == '__main__':
    main()

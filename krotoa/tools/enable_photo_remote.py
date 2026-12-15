#!/usr/bin/env python3
"""Enable outbound HTTPS requests using the existing photo inbox token."""
import json
from pathlib import Path
import subprocess
from install_adelaine_on_demand import PHONE, files, remote


def main():
    files(PHONE, {
        'krotoa/network-rootfs/usr/local/sbin/krotoa-photo-remote': 'usr/local/sbin/krotoa-photo-remote',
        'krotoa/network-rootfs/usr/local/sbin/krotoa-photo-command': 'usr/local/sbin/krotoa-photo-command',
        'krotoa/network-rootfs/etc/systemd/system/krotoa-photo-remote.service': 'etc/systemd/system/krotoa-photo-remote.service',
    })
    token = (Path.home() / '.config/krotoa-photos/token').read_bytes()
    remote(PHONE, 'umask 077; cat > /etc/krotoa/photo-keys/remote-token', token)
    config = {'url': 'https://krotoa.dylanmccapes.systems', 'token_file': '/etc/krotoa/photo-keys/remote-token'}
    remote(PHONE, 'umask 077; cat > /etc/krotoa/photo-remote.json', json.dumps(config).encode())
    subprocess.run(['systemctl', '--user', 'restart', 'krotoa-photos.service'], check=True)
    remote(PHONE, 'systemctl daemon-reload; systemctl enable --now krotoa-photo-remote.service')
    print('Authenticated outbound photo requests enabled; token was not printed.')


if __name__ == '__main__':
    main()

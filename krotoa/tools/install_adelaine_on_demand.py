#!/usr/bin/env python3
"""Deploy the bounded photo retrieval path; no new packages or secrets in git."""
import configparser
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[2]
PHONE = ['ssh', '-F', '/dev/null', '-i', str(Path.home() / '.ssh/id_ed25519'),
         '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5',
         '-o', 'StrictHostKeyChecking=yes', '-o', 'UserKnownHostsFile=' + str(ROOT / 'krotoa/config/krotoa-known-hosts-20261212'),
         'root@172.16.43.1']
PI = ['ssh', '-F', '/dev/null', '-i', str(Path.home() / '.ssh/id_adelaine'),
      '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5',
      '-o', 'StrictHostKeyChecking=yes', 'root@10.0.0.241']


def remote(target, command, data=None, timeout=60):
    p = subprocess.run(target + [command], input=data, capture_output=True, timeout=timeout)
    if p.returncode:
        # Remote errors must not include the secret-bearing input.
        raise RuntimeError(p.stderr.decode(errors='replace'))
    return p.stdout


def files(target, mapping):
    paths = ' '.join(shlex.quote('/' + path) for path in mapping.values())
    remote(target, 'backup=/var/backups/adelaine-on-demand; mkdir -p "$backup"; '
           'for path in ' + paths + '; do '
           'if test -f "$path" && ! test -e "$backup$path"; then '
           'mkdir -p "$backup$(dirname "$path")"; cp -p "$path" "$backup$path"; fi; done')
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tar:
        for source, dest in mapping.items():
            content = (ROOT / source).read_bytes()
            item = tarfile.TarInfo(dest)
            item.mode = 0o755 if '/sbin/' in dest else 0o644
            item.size = len(content)
            tar.addfile(item, io.BytesIO(content))
    remote(target, 'tar -xzf - -C /', buf.getvalue())


def main():
    if remote(PHONE, 'hostname').strip() != b'krotoa' or remote(PI, 'hostname').strip() != b'adelaine':
        raise RuntimeError('wrong target')
    remote(PHONE, "install -d -m 700 /etc/krotoa/photo-keys; test -f /etc/krotoa/photo-keys/adelaine || ssh-keygen -q -t ed25519 -N '' -C krotoa-photo-only -f /etc/krotoa/photo-keys/adelaine")
    key = remote(PHONE, 'cat /etc/krotoa/photo-keys/adelaine.pub').decode().strip()
    # The .pub sidecar on this image is stale. Derive only the public portion
    # from the active key over the already strictly verified SSH connection.
    key_info = remote(PI, 'dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key').decode()
    hostkey = next(line.split() for line in key_info.splitlines() if line.startswith('ssh-ed25519 '))
    profile = configparser.ConfigParser(interpolation=None)
    profile.read_string(remote(PHONE, 'cat /etc/NetworkManager/system-connections/krotoa-hotspot.nmconnection').decode())
    ssid, password = profile['wifi']['ssid'], profile['wifi-security']['psk']
    psk = password if len(password) == 64 and all(c in '0123456789abcdefABCDEF' for c in password) else hashlib.pbkdf2_hmac('sha1', password.encode(), ssid.encode(), 4096, 32).hex()
    payload = json.dumps({'key': key, 'ssid': ssid.encode().hex(), 'psk': psk}).encode()
    script = r'''
import json, os, pathlib, re, shutil, subprocess, sys
data=json.load(sys.stdin)
conf=pathlib.Path('/etc/wpa_supplicant/wpa_supplicant.conf')
backup=conf.with_name(conf.name+'.pre-photo-requests')
if not backup.exists(): shutil.copy2(conf, backup)
content=conf.read_text()
original=content
if 'id_str="krotoa-hotspot"' not in content:
    if re.search(r'ssid\s*=\s*"Krotoa"', content):
        raise RuntimeError('existing Krotoa block needs review')
    content+='\n# Explicit photo-transfer hotspot; never autoconnect.\nnetwork={\n    ssid='+data['ssid']+'\n    psk='+data['psk']+'\n    key_mgmt=WPA-PSK\n    disabled=1\n    id_str="krotoa-hotspot"\n}\n'
else:
    def disable(block):
        value=block.group()
        if re.search(r'^\s*disabled\s*=', value, re.M):
            return re.sub(r'^\s*disabled\s*=.*$', '    disabled=1', value, flags=re.M)
        return value[:-1]+'    disabled=1\n}'
    content=re.sub(r'network\s*=\s*\{[^}]*id_str="krotoa-hotspot"[^}]*\}', disable, content)
if content != original:
    conf.write_text(content)
    os.chmod(conf,0o600)
    subprocess.run(['wpa_cli','-i','wlan0','reconfigure'],check=True,stdout=subprocess.DEVNULL)
auth=pathlib.Path('/root/.ssh/authorized_keys')
line='no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty,command="/usr/local/sbin/adelaine-export" '+data['key']
lines=auth.read_text().splitlines()
if not any(data['key'].split()[1] in old for old in lines):
    auth.write_text('\n'.join(lines+[line])+'\n')
os.chmod(auth,0o600)
'''
    # Install the forced-command target before authorizing its key.
    files(PI, {f'fleet/adelaine/bin/{name}': f'usr/local/sbin/{name}' for name in
               ['adelaine-export', 'adelaine-visit', 'adelaine-net', 'adelaine-ble-agent', 'adelaine-boot', 'adelaine-ctl', 'adelaine-device']})
    files(PI, {'fleet/adelaine/systemd/adelaine-visit.service': 'etc/systemd/system/adelaine-visit.service'})
    remote(PI, 'python3 -c ' + shlex.quote(script), payload)
    remote(PI, 'systemctl disable --now krotoa-prefer-hotspot.timer 2>/dev/null || true; '
           'systemctl disable --now lighttpd.service; systemctl daemon-reload; '
           'systemctl restart adelaine-ble.service')
    files(PHONE, {
        'krotoa/network-rootfs/usr/local/sbin/krotoa-adelaine': 'usr/local/sbin/krotoa-adelaine',
        'krotoa/network-rootfs/etc/systemd/system/krotoa-adelaine.service': 'etc/systemd/system/krotoa-adelaine.service',
        'krotoa/network-rootfs/etc/systemd/system/krotoa-photo-ap-deadline.service': 'etc/systemd/system/krotoa-photo-ap-deadline.service',
    })
    conf = {'home_host': '10.0.0.241', 'hotspot_host': '10.42.0.199',
            'bluetooth_address': 'B8:27:EB:0B:38:78',
            'ssh_key': '/etc/krotoa/photo-keys/adelaine',
            'known_hosts': '/etc/krotoa/photo-keys/known_hosts'}
    remote(PHONE, 'umask 077; cat > /etc/krotoa/adelaine.json', json.dumps(conf).encode())
    remote(PHONE, 'umask 077; cat > /etc/krotoa/photo-keys/known_hosts',
           f'adelaine-photo {hostkey[0]} {hostkey[1]}\n'.encode())
    remote(PHONE, 'systemctl daemon-reload; systemctl disable --now krotoa-hotspot.service; nmcli connection modify krotoa-hotspot connection.autoconnect no; nmcli --wait 10 connection down krotoa-hotspot >/dev/null 2>&1 || true')
    print('Installed on-demand photo retrieval. Persistent hotspot disabled. No carrier settings changed.')


if __name__ == '__main__':
    main()

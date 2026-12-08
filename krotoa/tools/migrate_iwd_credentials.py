"""On-device migration of the operator's existing credentials; never print them."""
import os
from pathlib import Path
import re
import uuid

assert os.geteuid() == 0
assert Path('/sys/firmware/devicetree/base/serial-number').read_bytes().rstrip(b'\0') == b'ZL8324ZNRK'
source = Path('/root/krotoa-wifi-credential-format-20261208/wpa_supplicant-wlan0.conf.before')
assert source.stat().st_mode & 0o077 == 0
text = source.read_text()
assert len(re.findall(r'^\s*network\s*=\s*\{', text, re.M)) == 1
def value(key):
    values = re.findall(r'^\s*' + key + r'\s*=\s*(.*?)\s*$', text, re.M)
    assert len(values) == 1, 'Ambiguous credential fields'
    v = values[0]
    if v.startswith('"') and v.endswith('"'):
        v = v[1:-1]
    assert v and not any(c in v for c in '\r\n\\\x00'), 'Unsupported escaped credential; preserve for manual editing'
    return v
ssid, psk = value('ssid'), value('psk')
assert 1 <= len(ssid.encode()) <= 32
assert 8 <= len(psk.encode()) <= 63 or re.fullmatch('[0-9a-fA-F]{64}', psk)
# GKeyFile escaping: preserve whitespace at either end and literal separators.
def keyfile(v):
    return v.replace('\\', '\\\\').replace(' ', '\\s').replace('\t', '\\t')
dest = Path('/etc/NetworkManager/system-connections/krotoa-home.nmconnection')
dest.parent.mkdir(parents=True, exist_ok=True)
content = f'''[connection]
id=krotoa-home
uuid={uuid.uuid4()}
type=wifi
interface-name=wlan0
autoconnect=true

[wifi]
mode=infrastructure
ssid={keyfile(ssid)}
cloned-mac-address=02:4b:52:43:00:03

[wifi-security]
key-mgmt=wpa-psk
psk={keyfile(psk)}

[ipv4]
method=auto
dhcp-hostname=krotoa

[ipv6]
method=auto
dhcp-hostname=krotoa
'''
fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'w') as f:
    f.write(content)
print('Created private NetworkManager home profile from the existing on-device credentials.')

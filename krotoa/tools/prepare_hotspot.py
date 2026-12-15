#!/usr/bin/env python3
"""Stage Krotoa's WPA2 hotspot and a private Pi supplicant snippet.

Run on Krotoa as root. Does not activate the hotspot or change home Wi-Fi.
Requires NetworkManager/iwd, dnsmasq and nftables already installed.
Secrets remain on the phone; never copy the generated files into Git.
"""
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import uuid


def main():
    assert os.geteuid() == 0
    assert Path('/sys/firmware/devicetree/base/serial-number').read_bytes().rstrip(b'\0') == b'ZL8324ZNRK'
    for command in ('nmcli', 'dnsmasq', 'nft'):
        assert shutil.which(command), command
    profile = Path('/etc/NetworkManager/system-connections/krotoa-hotspot.nmconnection')
    private = Path('/var/lib/krotoa/hotspot')
    assert not profile.exists() and not private.exists(), 'Already staged: inspect existing files; do not replace secrets'
    os.umask(0o077)
    private.mkdir(mode=0o700)
    password = secrets.token_urlsafe(24)
    profile.write_text(f'''[connection]
id=krotoa-hotspot
uuid={uuid.uuid4()}
type=wifi
interface-name=wlan0
autoconnect=false

[wifi]
mode=ap
ssid=Krotoa
band=bg
channel=6

[wifi-security]
key-mgmt=wpa-psk
proto=rsn;
pairwise=ccmp;
group=ccmp;
psk={password}

[ipv4]
method=shared
address1=10.42.0.1/24
never-default=true

[ipv6]
method=disabled
''')
    profile.chmod(0o600)
    (private / 'pi-network.conf').write_text(f'''\n# Krotoa cellular hotspot; preserve existing home networks.
network={{
    ssid="Krotoa"
    psk="{password}"
    key_mgmt=WPA-PSK
    proto=RSN
    pairwise=CCMP
    group=CCMP
    priority=0
    disabled=1
    id_str="krotoa-hotspot"
}}
''')
    subprocess.run(['nmcli', 'connection', 'load', str(profile)], check=True)
    print('Staged Krotoa WPA2 hotspot on 2.4 GHz; not activated. Client secret remains private.')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Read-only workstation check of Krotoa -> LTE and Adelaine -> Krotoa.

Uses existing SSH keys and verified host keys. Makes one small HTTPS HEAD
request from the Pi. Prints sanitized JSON; never reads Wi-Fi passwords.
"""
import datetime
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PHONE_KEY = Path(os.environ.get('KROTOA_SSH_KEY', str(Path.home() / '.ssh/id_ed25519')))
ADELAINE_KEY = Path(os.environ.get('ADELAINE_KEY', str(Path.home() / '.ssh/id_adelaine')))
PHONE = ['ssh', '-i', str(PHONE_KEY), '-o', 'IdentitiesOnly=yes',
         '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8',
         '-o', 'StrictHostKeyChecking=yes', '-o',
         'UserKnownHostsFile=' + str(ROOT / 'config/krotoa-known-hosts-20261212')]
PI = ['ssh', '-i', str(ADELAINE_KEY), '-o', 'IdentitiesOnly=yes',
      '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8',
      '-o', 'StrictHostKeyChecking=accept-new', '-o', 'HostKeyAlias=adelaine',
      '-o', 'ProxyCommand=' + shlex.join(PHONE + ['-W', '%h:%p', 'root@172.16.43.1']),
      'root@10.42.0.199']

PHONE_CHECK = r'''
import json, subprocess
import configparser
from pathlib import Path
def run(*args):
    return subprocess.check_output(args, text=True, timeout=20).strip()
assert Path('/sys/firmware/devicetree/base/serial-number').read_bytes().rstrip(b'\0') == b'ZL8324ZNRK'
routes = json.loads(run('ip', '-4', '-j', 'route', 'show', 'default'))
cellular_state = run('ip', '-4', '-j', 'addr', 'show', 'dev', 'qmapmux0.0')
wifi_state = run('ip', '-4', '-j', 'addr', 'show', 'dev', 'wlan0')
profile = configparser.ConfigParser(interpolation=None)
profile.read('/etc/NetworkManager/system-connections/krotoa-cellular.nmconnection')
wifi_profile = 'krotoa-hotspot' if '10.42.0.1' in wifi_state else ''
print(json.dumps({
 'device_verified': True,
 'modem': {'modem.generic.state': 'connected' if any(r['dev'].startswith('qmapmux') for r in routes) and '100.' in cellular_state else cellular_state},
 'default_route_interfaces': [r['dev'] for r in routes],
 'apn': profile.get('gsm', 'apn', fallback=''),
 'wifi_connection': wifi_profile,
 'hotspot_service': 'active' if wifi_profile else 'inactive',
 'hotspot_enabled': 'enabled' if Path('/etc/systemd/system/NetworkManager.service.wants/krotoa-hotspot.service').exists() else 'disabled',
 'ui': run('systemctl', 'show', 'krotoa-search', '-p', 'ActiveState', '-p', 'NRestarts').splitlines(),
 'factory_partitions_unchanged': 'FAILED' not in run('sha256sum', '-c', '/run/krotoa-radio/calibration-before.sha256'),
 'nat': json.loads(run('nft', '-j', 'list', 'table', 'ip', 'nm-shared-wlan0')),
 'failed_units': run('systemctl', '--failed', '--no-legend', '--plain').splitlines(),
 'full_phone_reboot_tested': False
}))
'''


def run(args, **kwargs):
    return subprocess.check_output(args, text=True, timeout=45, **kwargs).strip()


def main():
    result = {'recorded_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'passed': False}
    try:
        result['phone'] = json.loads(run(PHONE + ['root@172.16.43.1', 'python3 -'], input=PHONE_CHECK))
        phone = result['phone']
        assert phone['wifi_connection'] == 'krotoa-hotspot'
        assert phone['default_route_interfaces'] and all(x.startswith('qmapmux') for x in phone['default_route_interfaces'])
        assert phone['modem']['modem.generic.state'] == 'connected'
        assert phone['factory_partitions_unchanged']
        assert run(PI + ['hostname']) == 'adelaine'
        result['pi'] = {'hostname': 'adelaine', 'address': '10.42.0.199',
                        'default_route': run(PI + ['ip -4 route show default']),
                        'wifi': run(PI + ["wpa_cli -i wlan0 status | grep -E '^(ssid|id_str|wpa_state|ip_address)='"]).splitlines()}
        assert 'via 10.42.0.1 dev wlan0' in result['pi']['default_route']
        assert 'ssid=Krotoa' in result['pi']['wifi']
        assert 'wpa_state=COMPLETED' in result['pi']['wifi']
        result['pi']['https'] = json.loads(run(PI + [
            "curl -4 --silent --show-error --head --output /dev/null "
            "--connect-timeout 10 --max-time 25 --write-out "
            + shlex.quote('{"http_code":%{http_code},"tls_verify":%{ssl_verify_result}}')
            + " https://deb.debian.org/debian/"]))
        assert result['pi']['https'] == {'http_code': 200, 'tls_verify': 0}
        result['passed'] = True
    except Exception as exc:
        result['error_type'] = type(exc).__name__
        result['error'] = str(exc)
    print(json.dumps(result, indent=2))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())

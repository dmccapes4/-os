"""Move files with OpenSSH scp over Wi-Fi, using BLE only to wake and settle the device.

    fleet_files.py get adelaine /srv/photos/a.jpg ~/photos/
    fleet_files.py put adelaine notes.txt /root/
    fleet_files.py get adelaine /srv/photos/a.jpg . --ssid Cafe --new

1. Over BLE: ask the device to join this machine's network.
2. Over Wi-Fi: scp, checked against the same pinned host key as the BLE link.
3. Over BLE: tell it to restore its radio. If that fails, its own timer does it.
"""
import argparse
import getpass
import ipaddress
import json
from pathlib import Path
import shlex
import subprocess
import sys

import fleet_ssh

HELPER = '/usr/local/bin/fleet-wifi'


class NudgeError(RuntimeError):
    pass


def over_ble(name, config, argv, secret=None, timeout=150):
    """Run the helper on the device. A passphrase goes through stdin, never argv."""
    user = config['peers'][name]['user']
    remote = ([] if user == 'root' else ['sudo', '-n']) + [HELPER, *argv]
    done = subprocess.run(fleet_ssh.ssh_args(name, config) + [shlex.join(remote)],
                          input=(secret + '\n') if secret is not None else '',
                          capture_output=True, text=True, timeout=timeout)
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        raise NudgeError(f'{name} did not answer over BLE: {done.stderr.strip()[-300:]}') from None
    if 'error' in answer:
        raise NudgeError(f"{name}: {answer['error']}")
    return answer


def local_ssid():
    done = subprocess.run(['nmcli', '-t', '-f', 'ACTIVE,SSID', 'device', 'wifi', 'list', '--rescan', 'no'],
                          capture_output=True, text=True, timeout=15)
    for line in done.stdout.splitlines():
        active, _, ssid = line.partition(':')
        if active == 'yes' and ssid:
            return ssid.replace('\\:', ':').replace('\\\\', '\\')
    raise NudgeError('This machine is not on Wi-Fi. Join a network first, or name one with --ssid')


def lan_address(answer):
    """Accept only an address on a private network; the host key proves who it is."""
    for text in answer.get('addresses', []):
        address = ipaddress.ip_address(text)
        if address.version == 4 and address.is_private and not address.is_loopback:
            return str(address)
    raise NudgeError('Device joined Wi-Fi but reported no local address')


def scp_args(name, config, address, direction, source, target):
    user = config['peers'][name]['user']
    ipaddress.ip_address(address)
    remote = f'{user}@{address}:'
    pair = [remote + source, target] if direction == 'get' else [source, remote + target]
    return ['scp', '-F', '/dev/null', '-r', '-p', '-i', config['identity_file'],
            '-o', 'IdentityAgent=none', '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
            '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no',
            '-o', 'GlobalKnownHostsFile=/dev/null', '-o', 'UserKnownHostsFile=' + config['known_hosts_file'],
            '-o', 'HostKeyAlias=fleet-' + name, '-o', 'ConnectTimeout=15',
            '-o', 'ServerAliveInterval=10', '-o', 'ServerAliveCountMax=3', '--', *pair]


def transfer(name, direction, source, target, config=None, ssid=None, secret=None,
             remember=False, minutes=15, say=print):
    config = config or fleet_ssh.registry()
    if name not in config['peers']:
        raise NudgeError(f'{name} is not enrolled in the fleet')
    ssid = ssid or local_ssid()
    say(f'{name}: asking over BLE to join {ssid}')
    request = ['up', '--ssid', ssid, '--minutes', str(minutes)]
    if secret is not None:
        request += ['--new'] + (['--remember'] if remember else [])
    # If this call is lost midway the device may still have joined, so always settle.
    borrowed = True
    try:
        answer = over_ble(name, config, request, secret)
        borrowed = answer.get('borrowed', True)
        address = lan_address(answer)
        say(f'{name}: on {ssid} at {address}, copying')
        # The lease bounds the copy: past it the device's Wi-Fi is off anyway.
        done = subprocess.run(scp_args(name, config, address, direction, source, target),
                              timeout=minutes * 60)
        if done.returncode:
            raise NudgeError(f'scp failed with exit code {done.returncode}')
    finally:
        if borrowed:
            try:
                over_ble(name, config, ['down'])
                say(f'{name}: Wi-Fi restored, back to BLE')
            except (NudgeError, subprocess.SubprocessError) as exc:
                say(f'{name}: could not confirm Wi-Fi off ({exc}); its timer ends within {minutes} min')


def main(argv=None):
    parser = argparse.ArgumentParser(description='Copy files over Wi-Fi, waking the device over BLE')
    parser.add_argument('direction', choices=['get', 'put'])
    parser.add_argument('peer')
    parser.add_argument('source')
    parser.add_argument('target')
    parser.add_argument('--ssid', help="network to use (default: this machine's)")
    parser.add_argument('--new', action='store_true', help='the device does not know this network; ask for its passphrase')
    parser.add_argument('--remember', action='store_true', help='let the device keep the new network')
    parser.add_argument('--minutes', type=int, default=15, help='longest time its Wi-Fi may stay on')
    args = parser.parse_args(argv)
    source, target = args.source, args.target
    if args.direction == 'get':
        target = str(Path(target).expanduser())
    else:
        source = str(Path(source).expanduser())
    secret = getpass.getpass('Wi-Fi passphrase: ') if args.new else None
    try:
        transfer(args.peer, args.direction, source, target, ssid=args.ssid, secret=secret,
                 remember=args.remember, minutes=args.minutes)
    except (NudgeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f'fleet-files: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())

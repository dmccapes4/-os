#!/usr/bin/env python3
"""Local inventory, event observation and offline packet review."""

from collections import defaultdict
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


STATE = Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'gadget-audit'
WIFI = os.environ.get('IFACE', 'wlan0')
WINDOW = os.environ.get('WINDOW', '1 hour ago')
USB_CLASSES = {'02': 'communications', '03': 'HID', '08': 'storage', '09': 'hub',
               '0a': 'network/data', '0e': 'video', 'e0': 'wireless', 'ff': 'vendor-specific'}


def setting(name, default, minimum=1, maximum=86400):
    value = os.environ.get(name, str(default))
    if not re.fullmatch(r'[0-9]{1,8}', value) or not minimum <= int(value) <= maximum:
        raise ValueError(f'{name} must be between {minimum} and {maximum}')
    return int(value)


def read(path):
    try:
        return path.read_text(errors='replace').strip()
    except OSError:
        return ''


def have(tool):
    return shutil.which(tool) is not None


def argv(command, privileged=False):
    if not have(command[0]):
        raise RuntimeError(f'{command[0]} is missing. See the package list in README.md.')
    if not privileged or os.geteuid() == 0:
        return list(command)
    if not have('sudo'):
        raise RuntimeError(f'{command[0]} needs administrator access')
    askpass = ['-A'] if os.environ.get('SUDO_ASKPASS') and os.environ.get('DISPLAY') else []
    return ['sudo', *askpass, '--', *command]


def run(*command, privileged=False):
    return subprocess.run(argv(command, privileged), check=False).returncode


def output(*command, timeout=12):
    result = subprocess.run(argv(command), capture_output=True, text=True, errors='replace',
                            timeout=timeout, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f'{command[0]} exited {result.returncode}')
    return result.stdout


def section(label, command):
    print(f'\n{label}', flush=True)
    try:
        return run(*command)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1


def bounded(command):
    return ('timeout', '--signal=INT', '--kill-after=3s',
            str(setting('DURATION', 30, maximum=3600)), *command)


def observe(command, privileged=False):
    code = run(*bounded(command), privileged=privileged)
    return 0 if code == 124 else code


def usb_inventory():
    devices = sorted(Path('/sys/bus/usb/devices').glob('*'))
    rows = []
    for device in devices:
        if not read(device / 'idVendor') or not read(device / 'devpath') or device.name.startswith('usb'):
            continue
        fields = {key: read(device / key) for key in ('idVendor', 'idProduct', 'manufacturer',
                                                      'product', 'serial', 'authorized')}
        interfaces = []
        for interface in sorted(device.glob(f'{device.name}:*')):
            cls = read(interface / 'bInterfaceClass')
            subclass = read(interface / 'bInterfaceSubClass')
            driver_link = interface / 'driver'
            driver = driver_link.resolve().name if driver_link.is_symlink() else 'none'
            net = ','.join(path.name for path in sorted((interface / 'net').glob('*')))
            detail = f'{cls}:{subclass} {USB_CLASSES.get(cls, "class")} [{driver}]'
            interfaces.append(f'{detail} net={net}' if net else detail)
        identity = f'{fields["idVendor"]}:{fields["idProduct"]}'
        description = ' '.join(part for part in (fields['manufacturer'], fields['product']) if part)
        suffix = f' serial={fields["serial"]}' if fields['serial'] else ''
        rows.append(f'{device.name} {identity} {description}{suffix} authorized={fields["authorized"]} '
                    + '; '.join(interfaces))
    return rows


def usb_roles():
    rows = []
    for port in sorted(Path('/sys/class/usb_role').glob('*')):
        rows.append(f'{port.name}: {read(port / "role")}')
    for controller in sorted(Path('/sys/class/udc').glob('*')):
        rows.append(f'{controller.name} device controller: {read(controller / "state")}')
    for gadget in sorted(Path('/sys/kernel/config/usb_gadget').glob('*')):
        active = [link.name for link in gadget.glob('configs/*/*') if link.is_symlink()]
        rows.append(f'{gadget.name} UDC={read(gadget / "UDC") or "unbound"}: {", ".join(sorted(active))}')
    return rows


def status():
    print(f'{datetime.now(timezone.utc).isoformat(timespec="seconds")}  {os.uname().nodename}  '
          f'{os.uname().release}')
    for label, command in (('Links', ('ip', '-brief', 'link')),
                           ('Radios', ('rfkill', 'list')),
                           ('USB controllers and devices', ('lsusb', '-t'))):
        section(label, command)


def network():
    for label, command in (('Addresses', ('ip', '-brief', 'address')),
                           ('IPv4 routes', ('ip', '-4', 'route', 'show')),
                           ('IPv6 routes', ('ip', '-6', 'route', 'show')),
                           ('Known neighbors', ('ip', 'neigh', 'show')),
                           ('Local listeners', ('ss', '-lntup')),
                           ('Current TCP and UDP sockets', ('ss', '-tunap'))):
        section(label, command)
    print('\nResolvers')
    print(read(Path('/etc/resolv.conf')) or 'No resolver file available')


def wifi():
    section('Wi-Fi devices', ('iw', 'dev'))
    section(f'{WIFI} link', ('iw', 'dev', WIFI, 'link'))
    if have('nmcli') and have('systemctl') and subprocess.run(
            ('systemctl', 'is-active', '--quiet', 'NetworkManager'), check=False).returncode == 0:
        section('Cached access points', ('nmcli', '-f', 'IN-USE,SSID,BSSID,CHAN,SIGNAL,SECURITY',
                                         'device', 'wifi', 'list', 'ifname', WIFI, '--rescan', 'no'))


def wifi_scan():
    if not WIFI or '/' in WIFI or not Path('/sys/class/net', WIFI).exists():
        raise ValueError(f'Interface unavailable: {WIFI}. See make status.')
    scan_failure = ''
    try:
        command = bounded(('iw', 'dev', WIFI, 'scan', 'passive'))
        result = subprocess.run(argv(command, privileged=True), capture_output=True,
                                text=True, errors='replace', check=False)
        if result.returncode == 0:
            print(result.stdout.rstrip() or 'Passive scan completed. No access points were reported.')
            return 0
        scan_failure = ('scan timed out' if result.returncode == 124 else
                        result.stderr.strip() or f'iw exited {result.returncode}')
    except RuntimeError as exc:
        scan_failure = str(exc)

    print(f'Fresh passive scan unavailable ({scan_failure})', file=sys.stderr)
    for command in (('iw', 'dev', WIFI, 'scan', 'dump'),
                    ('wpa_cli', '-i', WIFI, 'scan_results')):
        try:
            cached = output(*command)
        except (RuntimeError, subprocess.TimeoutExpired):
            continue
        if re.search(r'(?im)^(?:BSS |[0-9a-f]{2}(?::[0-9a-f]{2}){5}\t)', cached):
            print('Cached access points (timestamps may predate this scan)', flush=True)
            print(cached.rstrip())
            return 0
    print('No cached scan results are available. Check the Wi-Fi radio with make status.', file=sys.stderr)
    return 1


def bluetooth():
    for label, command in (('Controllers', ('bluetoothctl', 'list')),
                           ('Current controller', ('bluetoothctl', 'show')),
                           ('Paired devices', ('bluetoothctl', 'devices', 'Paired')),
                           ('Connected devices', ('bluetoothctl', 'devices', 'Connected'))):
        section(label, command)


def usb():
    section('USB devices', ('lsusb',))
    section('USB tree', ('lsusb', '-t'))
    section('Block devices', ('lsblk', '-o', 'NAME,TRAN,RM,RO,SIZE,FSTYPE,LABEL,MOUNTPOINTS'))
    print('\nInterface classes and drivers')
    print('\n'.join(usb_inventory()) or 'No USB peripherals enumerated')
    print('\nUSB roles and gadget functions')
    print('\n'.join(usb_roles()) or 'No USB device controller or role reported')


def usb_detail():
    busdev = os.environ.get('BUSDEV', '')
    if not re.fullmatch(r'[0-9]{1,3}:[0-9]{1,3}', busdev):
        raise ValueError('Set BUSDEV to a bus and device number from make usb, e.g. 001:004')
    return run('lsusb', '-v', '-s', busdev, privileged=True)


def capture():
    if not Path('/sys/class/net', WIFI).exists() or '/' in WIFI:
        raise ValueError(f'Interface unavailable: {WIFI}. See make status.')
    packets = setting('PACKETS', 10000, maximum=1000000)
    snaplen = setting('SNAPLEN', 256, minimum=64, maximum=65535)
    promiscuous = setting('PROMISC', 0, minimum=0, maximum=1)
    options = [] if promiscuous else ['-p']
    command = ['tcpdump', '-n', '-U', '-s', str(snaplen), '-c', str(packets),
               *options, '-i', WIFI, '-w', '-']
    if expression := os.environ.get('FILTER'):
        command += ['--', expression]
    if not have('tcpdump'):
        raise RuntimeError('tcpdump is missing. Install the tcpdump package.')
    if filename := os.environ.get('OUT'):
        dest = Path(filename).expanduser()
        stream = dest.open('xb')
    else:
        directory = STATE / 'captures'
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        prefix = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-')
        fd, name = tempfile.mkstemp(dir=directory, prefix=prefix, suffix='.pcap')
        dest = Path(name)
        stream = os.fdopen(fd, 'wb')
    try:
        with stream:
            result = subprocess.run(argv(bounded(command), privileged=True), stdout=stream, check=False)
    finally:
        size = dest.stat().st_size
        if size == 0:
            dest.unlink()
    if size == 0:
        raise RuntimeError(f'tcpdump produced no capture (exit {result.returncode})')
    print(f'Saved {dest} ({size} bytes)')
    return 0 if result.returncode == 124 else result.returncode


def capture_file():
    value = os.environ.get('FILE', '')
    if not value or not Path(value).expanduser().is_file():
        raise ValueError('Set FILE to a local packet capture')
    return str(Path(value).expanduser().resolve())


def review():
    filename = capture_file()
    if have('tshark'):
        return run('tshark', '-n', '-r', filename, '-q', '-z', 'endpoints,ip',
                   '-z', 'endpoints,ipv6', '-z', 'conv,tcp', '-z', 'conv,udp')
    packets = setting('PACKETS', 10000, maximum=1000000)
    return run('tcpdump', '-nn', '-q', '-tttt', '-c', str(packets), '-r', filename)


def arp_review():
    filename = capture_file()
    result = output('tshark', '-n', '-r', filename, '-Y', 'arp', '-T', 'fields',
                    '-E', 'occurrence=f', '-e', 'arp.src.proto_ipv4', '-e', 'arp.src.hw_mac', timeout=None)
    observed = defaultdict(set)
    for line in result.splitlines():
        address, _, mac = line.partition('\t')
        if address and address != '0.0.0.0' and mac:
            observed[address].add(mac)
    print('IPv4 address → observed ARP sender MAC addresses')
    for address in sorted(observed, key=ipaddress.IPv4Address):
        macs = observed[address]
        marker = '   [multiple MACs: investigate]' if len(macs) > 1 else ''
        print(f'{address}  {", ".join(sorted(macs))}{marker}')


def dns_review():
    return run('tshark', '-n', '-r', capture_file(), '-Y', 'dns.flags.response == 0',
               '-T', 'fields', '-E', 'header=y', '-E', 'occurrence=f',
               '-e', 'frame.time', '-e', 'ip.src', '-e', 'ipv6.src',
               '-e', 'ip.dst', '-e', 'ipv6.dst', '-e', 'dns.qry.name')


def snapshot():
    values = {'USB devices and interfaces': usb_inventory(), 'USB controller roles': usb_roles()}
    for label, command in (
        ('Interfaces', ('ip', '-brief', 'link')),
        ('Addresses', ('ip', '-brief', 'address')),
        ('Default routes', ('ip', '-o', 'route', 'show', 'default')),
        ('IPv6 default routes', ('ip', '-o', '-6', 'route', 'show', 'default')),
        ('Neighbors', ('ip', 'neigh', 'show')),
        ('Listening sockets', ('ss', '-H', '-lntu')),
        ('Paired Bluetooth devices', ('bluetoothctl', 'devices', 'Paired')),
    ):
        try:
            lines = [line.split() for line in output(*command).splitlines() if line.strip()]
            if label == 'Neighbors':
                lines = [line[:line.index('lladdr') + 2] for line in lines if 'lladdr' in line]
            elif label == 'Listening sockets':
                lines = [[line[0], line[4]] for line in lines if len(line) > 4]
            elif label == 'IPv6 default routes':
                lines = [line[:line.index('expires')] + line[line.index('expires') + 2:]
                         if 'expires' in line else line for line in lines]
            values[label] = sorted({' '.join(line) for line in lines})
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            values[label] = None
            print(f'{label} unavailable: {exc}', file=sys.stderr)
    values['DNS resolvers and search domains'] = [line.strip() for line in
        read(Path('/etc/resolv.conf')).splitlines() if line.startswith(('nameserver ', 'search ', 'domain '))]
    return values


def baseline(compare=False):
    path = Path(os.environ.get('BASELINE') or STATE / 'baseline.json').expanduser()
    if compare:
        with path.open() as source:
            previous = json.load(source)
        print(f'Baseline recorded {previous["utc"]}: {path}')
        current = snapshot()
        changes = 0
        for section_name, before in previous['observations'].items():
            after = current.get(section_name)
            if before is None or after is None:
                print(f'{section_name}: unavailable for comparison')
                continue
            added, removed = sorted(set(after) - set(before)), sorted(set(before) - set(after))
            if added or removed:
                changes += len(added) + len(removed)
                print(f'\n{section_name}')
                print('\n'.join([*(f'+ {value}' for value in added), *(f'- {value}' for value in removed)]))
        print(f'\n{changes} inventory change(s). Verify unexpected changes against a known-good source.')
        return
    values = snapshot()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open('x') as dest:
        json.dump({'utc': datetime.now(timezone.utc).isoformat(), 'observations': values}, dest, indent=2)
        dest.write('\n')
    print(f'Saved baseline: {path}')


def main(target):
    actions = {
        'status': status, 'net': network,
        'firewall': lambda: run('nft', 'list', 'ruleset', privileged=True),
        'ssh-log': lambda: run('journalctl', '--no-pager', '--since', WINDOW, '-u', 'ssh', '-u', 'sshd', privileged=True),
        'net-watch': lambda: observe(('ip', 'monitor', 'link', 'address', 'route', 'neigh')),
        'wifi': wifi, 'wifi-capabilities': lambda: run('iw', 'list'),
        'wifi-scan': wifi_scan,
        'ble': bluetooth,
        'ble-scan': lambda: run('bluetoothctl', '--timeout', str(setting('DURATION', 15, maximum=120)), 'scan', 'le'),
        'ble-events': lambda: observe(('btmon', '-t'), privileged=True),
        'usb': usb, 'usb-detail': usb_detail,
        'usb-watch': lambda: observe(('udevadm', 'monitor', '--udev', '--subsystem-match=usb', '--property')),
        'usb-log': lambda: run('journalctl', '-k', '--no-pager', '--since', WINDOW, '-g',
                               'usb|xhci|dwc2|scsi|hid|cdc_ether|cdc_ncm|rndis', privileged=True),
        'usb-policy': lambda: run('usbguard', 'list-devices', privileged=True),
        'capture': capture, 'review': review, 'arp-review': arp_review, 'dns-review': dns_review,
        'baseline': baseline, 'check': lambda: baseline(compare=True),
    }
    if target not in actions:
        raise ValueError(f'Unknown target {target}')
    return actions[target]() or 0


if __name__ == '__main__':
    os.umask(0o077)
    try:
        sys.exit(main(sys.argv[1] if len(sys.argv) == 2 else ''))
    except FileExistsError as exc:
        sys.exit(f'File already exists: {exc.filename}. Choose a new OUT or BASELINE path.')
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))

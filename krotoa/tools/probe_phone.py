#!/usr/bin/env python3
"""Bounded, read-only inventory. Never waits indefinitely for a missing phone."""
import datetime
import json
from pathlib import Path
import socket
import subprocess

w = Path(__file__).resolve().parents[1]
serial = json.loads((w / 'config/build.json').read_text())['target_serial']

def run(args, timeout=8):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return {'argv': args, 'returncode': p.returncode, 'stdout': p.stdout, 'stderr': p.stderr}
    except subprocess.TimeoutExpired as exc:
        return {'argv': args, 'timed_out': True,
                'stdout': (exc.stdout or b'').decode(errors='replace'),
                'stderr': (exc.stderr or b'').decode(errors='replace')}

now = datetime.datetime.now(datetime.timezone.utc)
listing = run(['fastboot', 'devices', '-l'])
report = {'created_utc': now.isoformat(), 'host': socket.gethostname(), 'target_serial': serial,
          'device_writes': False, 'fastboot_devices': listing, 'usb_devices': run(['lsusb'])}
# Some fastboot versions put the USB path on a separate indented line.
# A path continuation is not a second device.
present = [parts[0] for line in listing.get('stdout', '').splitlines()
           if len(parts := line.split()) >= 2 and parts[1].lower() == 'fastboot']
if present.count(serial) == 1:
    report['status'] = 'target_detected_read_only_queries'
    report['queries'] = [run(['fastboot', '-s', serial, 'getvar', key]) for key in
                         ('product', 'serialno', 'current-slot', 'securestate', 'secure', 'battery-voltage',
                          'partition-size:boot_a', 'partition-size:boot_b', 'partition-size:userdata')]
else:
    report['status'] = 'target_absent_or_ambiguous_no_queries_sent'
output = w / 'evidence' / ('usb-probe-' + now.strftime('%Y%m%dT%H%M%SZ') + '.json')
output.write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps({'status': report['status'], 'evidence': str(output), 'devices': present}, indent=2))

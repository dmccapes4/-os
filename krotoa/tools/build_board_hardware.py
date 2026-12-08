#!/usr/bin/env python3
"""Derive the charging/RTC board candidate; run only in pinned /work builder."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import argparse

parser = argparse.ArgumentParser()
parser.add_argument('--rtc-write-test', action='store_true', help='Reproduce superseded R1 clock experiment')
args = parser.parse_args()

w = Path('/work')
base = w / 'artifacts/board-20261207-cw2217/sm6225-motorola-fogona-krotoa.dtb'
expected = '8948b6519bca987b9b6a7c3e8336470984ada3f9098f91bc59afbde9e01f96e9'
assert hashlib.sha256(base.read_bytes()).hexdigest() == expected
out = w / ('artifacts/board-20261208-hardware-r1' if args.rtc_write_test else 'artifacts/board-20261208-hardware-r2')
out.mkdir()  # Previous candidates are immutable.
dtb = out / base.name
shutil.copyfile(base, dtb)
gauge = '/soc@0/geniqup@4ac0000/i2c@4a88000/fuel-gauge@64'
charger = '/soc@0/geniqup@4ac0000/i2c@4a84000/charger@6a'
rtc = '/soc@0/spmi@1c40000/pmic@0/rtc@6000'


def put(node, key, *values, kind=None):
    subprocess.run(['fdtput'] + (['-t', kind] if kind else []) +
                   [str(dtb), node, key, *map(str, values)], check=True)


put(gauge, 'compatible', 'cellwise,cw2217-readonly', kind='s')
if args.rtc_write_test:
    put(rtc, 'allow-set-time')  # R1 rejected: SPMI ownership denies this write.
for prop in ('kangaroo,charge-temperature-min-decicelsius',
             'kangaroo,charge-temperature-max-decicelsius'):
    subprocess.run(['fdtput', '-d', str(dtb), charger, prop], check=True)
# State conservative qualification limits in both DT and the driver caps.
for prop, value in {'ti,battery-regulation-voltage': 4208000,
                    'ti,charge-current': 480000,
                    'ti,termination-current': 90000,
                    'ti,precharge-current': 120000}.items():
    put(charger, prop, value, kind='u')
dts = dtb.with_suffix('.dts')
subprocess.run(['dtc', '-q', '-I', 'dtb', '-O', 'dts', '-o', str(dts), str(dtb)], check=True)
manifest = {
    'status': 'candidate_pending_installed_boot_test',
    'serial': 'ZL8324ZNRK', 'base_sha256': expected,
    'changes': ['read-only CW2217 driver', 'conservative charging qualification limits'],
    'rtc_write_test': args.rtc_write_test,
    'files': {p.name: {'bytes': p.stat().st_size,
                     'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
              for p in (dtb, dts)},
}
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps(manifest, indent=2))

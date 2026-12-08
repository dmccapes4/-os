#!/usr/bin/env python3
"""Package the observed Krotoa board variant; never accesses a phone."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

w = Path('/work')
c = json.loads((w / 'config/build.json').read_text())
out = w / 'artifacts' / c['board_release']
assert not out.exists(), 'Preserve earlier board candidates'
ref = w / 'artifacts/reference/sm6225-motorola-fogona-icnl9916c.dtb'
assert hashlib.sha256(ref.read_bytes()).hexdigest() == 'dbd6a9b74949ac496b04cd31a71a8334c77949711fbdbd2d2fc6e5596b20340e'
s = subprocess.check_output(['dtc', '-q', '-I', 'dtb', '-O', 'dts', str(ref)], text=True)
evidence = json.loads((w / 'evidence/cw2217-identification-20261207.json').read_text())
assert evidence['device_serial'] == c['target_serial'] and evidence['profile_matches_original_cw_dtb']
cells = re.search(r'cellwise,battery-profile = <([^>]+)>', s).group(1).split()
profile = b''.join(int(v, 16).to_bytes(4, 'big') for v in cells)
assert len(profile) == 80 and hashlib.sha256(profile).hexdigest() == evidence['profile_sha256']
assert 'richtek,rt9426a' not in s and 'cellwise,cw221X' in s
assert 'serial-number' not in s
s = s.replace('/ {\n', '/ {\n\tserial-number = "' + c['target_serial'] + '";\n', 1)
marker = '\t\t\t\t\tbattery-temperature-supply = <0x4f>;\n'
assert s.count(marker) == 1
s = s.replace(marker, marker + '''\t\t\t\t\tpost-init-providers = <0x4f>;
\t\t\t\t\tlinux,skip-reset;
\t\t\t\t\tkangaroo,charge-temperature-min-decicelsius = <150>;
\t\t\t\t\tkangaroo,charge-temperature-max-decicelsius = <400>;
''')
out.mkdir(parents=True)
dts = out / 'sm6225-motorola-fogona-krotoa.dts'
dtb = out / 'sm6225-motorola-fogona-krotoa.dtb'
dts.write_text(s)
subprocess.run(['dtc', '-q', '-I', 'dts', '-O', 'dtb', '-o', str(dtb), str(dts)], check=True)
manifest = {'status': 'candidate_for_ram_test', 'device_serial': c['target_serial'],
            'source_sha256': hashlib.sha256(ref.read_bytes()).hexdigest(),
            'gauge': 'CW2217; existing on-chip profile matched before enabling driver',
            'gauge_profile_sha256': evidence['profile_sha256'],
            'charger': 'module remains blacklisted; temperature guard properties retained',
            'files': {p.name: {'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
                      for p in (dts, dtb)}}
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
for p in out.iterdir(): os.chown(p, 1000, 1000)
os.chown(out, 1000, 1000)
print(json.dumps(manifest, indent=2))

#!/usr/bin/python3
"""Enable the public PreferredBearer API once; leave radio/security policy intact."""
from pathlib import Path
import re
import subprocess

path = Path('/etc/bluetooth/main.conf')
original = path.read_text()
if re.search(r'^Experimental=true\s*$', original, re.M):
    raise SystemExit(0)
if re.search(r'^Experimental=', original, re.M):
    updated = re.sub(r'^Experimental=.*$', 'Experimental=true', original, flags=re.M)
else:
    if '[General]' not in original:
        raise SystemExit('Bluetooth [General] section missing; not rewriting configuration')
    updated = original.replace('[General]', '[General]\nExperimental=true', 1)
backup = path.with_name('main.conf.pre-pouch-photos')
if not backup.exists():
    backup.write_text(original)
path.write_text(updated)
subprocess.run(['systemctl', 'restart', 'bluetooth'], check=True)

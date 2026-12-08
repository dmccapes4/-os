#!/usr/bin/env python3
"""Fail closed before rmtfs if its private storage is absent or unsafe."""
import hashlib
import os
from pathlib import Path
import stat

root = Path('/var/lib/krotoa/modem-storage')
assert os.geteuid() == 0
st = root.lstat()
assert stat.S_ISDIR(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o077
for name in ('modem_fs1', 'modem_fs2', 'modem_fsc', 'modem_fsg'):
    p = root / name
    st = p.lstat()
    assert stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o077
    assert st.st_nlink == 1 and 0 < st.st_size <= 16 * 1024 * 1024
assert hashlib.sha256((root / 'modem_fsg').read_bytes()).hexdigest() == 'b8d4c7eef11c18b484ab4b266af8bb97ceebf6d50aa760c5f8008139c4616165'
print('Validated private modem storage and tested stock FSG image.')

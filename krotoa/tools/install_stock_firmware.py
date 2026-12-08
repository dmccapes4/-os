"""Install only the requested firmware from this handset's read-only stock mounts.

Run on Krotoa after mounting modem_b and bluetooth_b ro,noload. No block writes.
Existing different files cause refusal; the receipt is created only once.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess

assert os.geteuid() == 0
assert Path('/sys/firmware/devicetree/base/serial-number').read_bytes().rstrip(b'\0') == b'ZL8324ZNRK'
receipt = Path('/var/lib/krotoa/firmware/stock-20261208.json')
assert not receipt.exists(), 'Preserve the existing receipt; use a new migration.'
roots = {
    'modem': '29bbd4e7-572e-2d54-95f1-1b907ed49173',
    'bluetooth': '43cf940a-7433-5903-560f-6dcf77c8b4dd',
}
for name, uuid in roots.items():
    mount = f'/mnt/krotoa-stock/{name}'
    info = json.loads(subprocess.check_output(['findmnt', '-J', '-T', mount, '-o', 'SOURCE,TARGET,OPTIONS']))['filesystems'][0]
    assert info['target'] == mount
    assert {'ro', 'nodev', 'noexec', 'nosuid'}.issubset(set(info['options'].split(',')))
    actual = subprocess.check_output(['blkid', '-s', 'PARTUUID', '-o', 'value', info['source']], text=True).strip()
    assert actual == uuid

modem = Path('/mnt/krotoa-stock/modem/image')
bluetooth = Path('/mnt/krotoa-stock/bluetooth/image')
pairs = [(bluetooth / n, Path('/lib/firmware/qca') / n) for n in ('apbtfw11.tlv', 'apnv11.bin')]
pairs += [(modem / 'venus.mbn', Path('/lib/firmware/venus.mbn'))]
for stem in ('ipa_fws', 'cdsp'):
    mdt = modem / f'{stem}.mdt'
    data = mdt.read_bytes()
    assert data[:6] == b'\x7fELF\x01\x01', 'Expected little-endian ELF32 MDT'
    header = struct.unpack_from('<16sHHIIIIIHHHHHH', data)
    phoff, phsize, phnum = header[5], header[9], header[10]
    assert phsize == 32
    for i in range(phnum):
        typ, offset, _, _, filesz, _, flags, _ = struct.unpack_from('<IIIIIIII', data, phoff + phsize * i)
        # Qualcomm hash/signature entries are not memory load segments.
        if typ == 1 and filesz and (flags & (7 << 24)) != (2 << 24):
            segment = modem / f'{stem}.b{i:02d}'
            assert segment.is_file() and segment.stat().st_size == filesz, segment
    pairs.extend((p, Path('/lib/firmware') / p.name) for p in sorted(modem.glob(stem + '.b[0-9][0-9]')))
    pairs.append((mdt, Path('/lib/firmware') / mdt.name))

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

records = []
for src, dst in pairs:
    assert src.is_file() and not src.is_symlink()
    sha = digest(src)
    if dst.exists():
        assert not dst.is_symlink() and digest(dst) == sha, f'Refusing to overwrite different {dst}'
    records.append({'source': str(src), 'destination': str(dst), 'sha256': sha, 'bytes': src.stat().st_size})
for record in records:
    src, dst = Path(record['source']), Path(record['destination'])
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        shutil.copyfile(src, dst)
    os.chown(dst, 0, 0)
    dst.chmod(0o644)
    assert digest(dst) == record['sha256']
receipt.parent.mkdir(parents=True, exist_ok=True)
with receipt.open('x') as f:
    json.dump({'serial': 'ZL8324ZNRK', 'partitions': roots, 'files': records,
               'qualification': 'Copied and hash verified; driver initialization not yet tested.'}, f, indent=2)
    f.write('\n')
print(f'Installed and verified {len(records)} firmware files. Receipt: {receipt}')

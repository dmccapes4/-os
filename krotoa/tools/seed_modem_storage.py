#!/usr/bin/env python3
"""One-time, private modem storage seed for Krotoa's tested RET configuration.

Requires the original fsg_b mounted ro,noload. Factory partitions are read only.
Refuses to reseed existing working storage, preserving modem updates on reboot.
"""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

DEST = Path('/var/lib/krotoa/modem-storage')
EXPECTED_FSG = 'b8d4c7eef11c18b484ab4b266af8bb97ceebf6d50aa760c5f8008139c4616165'
PARTS = {
    'modem_fs1': '964166a1-e257-0cff-88c1-64009dfd7ce2',
    'modem_fs2': 'f472a213-3d44-0eca-7a76-d6116fc8f5a3',
    'modem_fsc': '3e7f0f50-db6b-ab54-3c80-336996f525a5',
}


def sha(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    assert os.geteuid() == 0
    assert Path('/sys/firmware/devicetree/base/serial-number').read_bytes().rstrip(b'\0') == b'ZL8324ZNRK'
    assert Path('/sys/bus/platform/devices/mmi-unit-info/radio').read_text().strip() == 'RET'
    modems = [p for p in Path('/sys/class/remoteproc').glob('remoteproc*')
              if (p / 'name').read_text().strip() == 'modem']
    assert len(modems) == 1 and (modems[0] / 'state').read_text().strip() == 'offline'
    assert not DEST.exists() and not DEST.is_symlink()
    mount = '/mnt/krotoa-cellular-stock/fsg'
    info = json.loads(subprocess.check_output([
        'findmnt', '-J', '-T', mount, '-o', 'SOURCE,TARGET,OPTIONS']))['filesystems'][0]
    assert info['target'] == mount
    assert {'ro', 'nodev', 'noexec', 'nosuid'}.issubset(info['options'].split(','))
    assert subprocess.check_output(['blkid', '-s', 'PARTUUID', '-o', 'value', info['source']],
                                   text=True).strip() == '22f95e2a-ccc8-ebac-0dc1-a027179ac78c'
    source = Path(mount) / 'fogona_ret.img.gz'
    assert not source.is_symlink()
    with gzip.open(source, 'rb') as stream:
        image = stream.read(1024 * 1024 + 1)
    assert len(image) == 86952 and hashlib.sha256(image).hexdigest() == EXPECTED_FSG
    os.umask(0o077)
    staging = DEST.with_name(DEST.name + '.staging')
    staging.mkdir(mode=0o700)
    receipt = {'fsg_source': str(source), 'fsg_compressed_sha256': sha(source), 'files': {}}
    for name, uuid in PARTS.items():
        src = Path('/dev/disk/by-partuuid') / uuid
        before = sha(src)
        with src.open('rb') as inp, (staging / name).open('xb') as out:
            shutil.copyfileobj(inp, out, 1024 * 1024)
            out.flush()
            os.fsync(out.fileno())
        assert sha(staging / name) == before == sha(src)
        receipt['files'][name] = {'source_partuuid': uuid, 'initial_sha256': before,
                                  'bytes': (staging / name).stat().st_size}
    with (staging / 'modem_fsg').open('xb') as out:
        out.write(image)
        out.flush()
        os.fsync(out.fileno())
    receipt['files']['modem_fsg'] = {'initial_sha256': EXPECTED_FSG, 'bytes': len(image)}
    (staging / 'seed.json').write_text(json.dumps(receipt, indent=2) + '\n')
    os.sync()
    staging.rename(DEST)
    print('Private modem storage seeded; originals unchanged.')


if __name__ == '__main__':
    main()

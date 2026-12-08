#!/usr/bin/env python3
"""Seed TQFTP's working directory from this handset's own factory files.

Run on Krotoa with krotoa-radio stopped. Mount persist read-only with journal
replay disabled first. Originals and pre-existing working files are never
overwritten. Private backup data stays on the phone, not in the repository.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

MOUNT = Path('/mnt/krotoa-cellular-stock/persist')
SOURCE = MOUNT / 'rfs/msm/mpss'
DEST = Path('/var/lib/tqftpserv')
BACKUP = Path('/var/backups/krotoa/modem-factory-files-20261208')
RECEIPT = Path('/var/lib/krotoa/firmware/modem-factory-files-20261208.json')
PARTUUID = '0b4b5199-b7f7-7631-15ee-55b20d2a608c'
FILES = ('dhob.bin', 'shob.bin', 'datablock/id_00', 'datablock/slid_00',
         'ticf.bin', 'mot_rfs/imei_sv')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    assert os.geteuid() == 0
    assert Path('/sys/firmware/devicetree/base/serial-number').read_bytes().rstrip(b'\0') == b'ZL8324ZNRK'
    assert subprocess.run(['systemctl', 'is-active', '--quiet', 'krotoa-radio']).returncode != 0
    states = [p.read_text().strip() for p in Path('/sys/class/remoteproc').glob('remoteproc*/state')
              if (p.parent / 'name').read_text().strip() == 'modem']
    assert states == ['offline']
    assert not RECEIPT.exists() and not BACKUP.exists()
    info = json.loads(subprocess.check_output([
        'findmnt', '-J', '-T', str(MOUNT), '-o', 'SOURCE,TARGET,OPTIONS']))['filesystems'][0]
    assert info['target'] == str(MOUNT)
    assert {'ro', 'nodev', 'noexec', 'nosuid'}.issubset(set(info['options'].split(',')))
    assert subprocess.check_output(['blkid', '-s', 'PARTUUID', '-o', 'value',
                                    info['source']], text=True).strip() == PARTUUID
    partition = Path(info['source'])
    before = sha(partition)
    records = []
    for name in FILES:
        src, dst = SOURCE / name, DEST / name
        assert src.is_file() and not src.is_symlink()
        assert 0 < src.stat().st_size <= 1024 * 1024
        for parent in (SOURCE, DEST, src.parent, dst.parent):
            assert not parent.is_symlink()
        assert not dst.exists() and not dst.is_symlink(), f'Refusing to replace {dst}'
        records.append({'name': name, 'bytes': src.stat().st_size, 'sha256': sha(src)})
    os.umask(0o077)
    BACKUP.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(DEST, BACKUP)
    BACKUP.chmod(0o700)
    for record in records:
        name = record['name']
        dst = DEST / name
        dst.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (SOURCE / name).open('rb') as inp, dst.open('xb') as out:
            shutil.copyfileobj(inp, out)
            out.flush()
            os.fsync(out.fileno())
        dst.chmod(0o600)
        assert sha(dst) == record['sha256']
    assert sha(partition) == before
    RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    with RECEIPT.open('x') as out:
        json.dump({'source_partuuid': PARTUUID, 'persist_sha256': before,
                   'persist_unchanged': True, 'files': records,
                   'qualification': 'Copy and hashes verified; runtime test pending',
                   'private_backup': str(BACKUP)}, out, indent=2)
        out.write('\n')
    print(f'Copied and verified {len(records)} factory files. Original persist unchanged.')


if __name__ == '__main__':
    main()

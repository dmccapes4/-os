#!/usr/bin/env python3
"""Herrij: resumable SFTP copies of closed clips, SHA-256 verified before publish.

Never removes recordings from the Pi or expires archive files. Refuses to write
unless the requested external volume is mounted, avoiding root-SD fallback.
"""
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

NAME = re.compile(r'\d{8}T\d{6}Z-[0-9a-f]{12}-clip-\d{6,}\.mkv')
SSH = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8',
       '-o', 'ServerAliveInterval=10', '-o', 'ServerAliveCountMax=2']


def check_volume(config):
    mount = Path(config['mount'])
    # Access triggers the configured automount. A failed/missing disk must fail.
    with os.scandir(mount) as entries:
        next(entries, None)
    info = json.loads(subprocess.check_output([
        'findmnt', '-J', '-T', str(mount / 'videos'), '-o', 'UUID,TARGET,OPTIONS'], text=True))['filesystems'][0]
    if info.get('uuid') != config['volume_uuid'] or info['target'] != str(mount):
        raise RuntimeError('AKASHAMINOR is not mounted at the expected path/UUID')
    if 'rw' not in info['options'].split(','):
        raise RuntimeError('Archive volume is read-only')
    dest = Path(config['destination'])
    if not dest.resolve().is_relative_to(mount.resolve()):
        raise RuntimeError('Archive destination escapes its volume')
    return dest


def digest(path):
    sha = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            sha.update(block)
    return sha.hexdigest()


def manifest(text):
    rows = []
    for line in text.splitlines():
        parts = line.split('\t')
        if len(parts) != 3 or not NAME.fullmatch(parts[0]):
            continue
        name, size, modified = parts[0], int(parts[1]), float(parts[2])
        if size > 0:
            rows.append((modified, name, size))
    return sorted(rows)


def remote_hash(config, name):
    path = config['remote_directory'] + '/' + name
    value = subprocess.check_output(SSH + [config['host'], 'sha256sum ' + shlex.quote(path)],
                                    text=True, timeout=90).split()[0]
    if not re.fullmatch('[0-9a-f]{64}', value):
        raise RuntimeError('Invalid remote checksum')
    return value


def copy_clip(config, dest, name, size, modified):
    if dest.is_symlink():
        raise RuntimeError('Archive target must not be a symlink')
    receipt = dest.with_suffix('.mkv.json')
    if dest.exists() and receipt.is_file() and not receipt.is_symlink():
        previous = json.loads(receipt.read_text())
        if (dest.stat().st_size == size == previous.get('bytes')
                and previous.get('source_mtime') == modified
                and previous.get('source') == name and previous.get('verified') is True):
            return False
    expected = remote_hash(config, name)
    if dest.exists():
        if digest(dest) != expected:
            raise RuntimeError('Existing archive differs; refusing overwrite: ' + name)
    else:
        partial = dest.with_suffix('.mkv.part')
        if partial.is_symlink():
            raise RuntimeError('Partial target must not be a symlink')
        if shutil.disk_usage(dest.parent).free < size + config['reserve_bytes']:
            raise RuntimeError('Archive reserve reached; keep source clips on Adelaine')
        remote = config['remote_directory'] + '/' + name
        for attempt in range(2):
            verb = 'reget' if partial.exists() else 'get'
            batch = f'{verb} "{remote}" "{partial}"\n'
            subprocess.run(['sftp', '-q', '-b', '-', '-o', 'BatchMode=yes',
                            '-o', 'ConnectTimeout=8', '-o', 'ServerAliveInterval=10',
                            '-o', 'ServerAliveCountMax=2', config['host']], input=batch,
                           text=True, check=True, timeout=600, stdout=subprocess.DEVNULL)
            if partial.stat().st_size == size and digest(partial) == expected:
                break
            partial.unlink()  # Only this unverified local download; source stays intact.
        else:
            raise RuntimeError('Downloaded checksum mismatch: ' + name)
        with partial.open('rb') as stream:
            os.fsync(stream.fileno())
        partial.rename(dest)
        os.utime(dest, (modified, modified))
    data = {'source': name, 'source_mtime': modified, 'bytes': size,
            'sha256': expected, 'verified': True,
            'verified_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    temp = receipt.with_suffix('.json.tmp')
    with temp.open('w') as stream:
        stream.write(json.dumps(data, indent=2) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(receipt)
    fd = os.open(dest.parent, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return True


def main():
    os.umask(0o027)
    config = json.loads(Path('/etc/herrij-camera-offload.json').read_text())
    if sys.argv[1:] == ['--check-volume']:
        check_volume(config)
        print('Archive volume verified writable.')
        return 0
    state = Path.home() / '.local/state/adelaine-offload'
    state.mkdir(parents=True, exist_ok=True)
    report = {'started_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'copied': 0, 'already_archived': 0, 'bytes_verified': 0, 'success': False}
    with (state / 'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            archive = check_volume(config)
            remote = shlex.quote(config['remote_directory'])
            listing = subprocess.check_output(SSH + [config['host'],
                "find " + remote + " -maxdepth 1 -type f -name '*.mkv' -printf '%f\\t%s\\t%T@\\n'"],
                text=True, timeout=30)
            rows = manifest(listing)
            report['snapshot_clips'] = len(rows)
            # One finite snapshot; footage recorded during offload waits for next run.
            for modified, name, size in rows:
                check_volume(config)
                day = datetime.datetime.fromtimestamp(modified, datetime.timezone.utc).strftime('%Y-%m-%d')
                directory = archive / day
                if directory.is_symlink():
                    raise RuntimeError('Archive day directory must not be a symlink')
                directory.mkdir(parents=True, exist_ok=True)
                if copy_clip(config, directory / name, name, size, modified):
                    report['copied'] += 1
                    report['bytes_verified'] += size
                    print('Archived and verified ' + name, flush=True)
                else:
                    report['already_archived'] += 1
            report['motion_logs_copied'] = copy_motion(config, archive)
            report['success'] = True
        except Exception as exc:
            report['error'] = str(exc)
        finally:
            report['finished_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
            (state / 'last-run.json').write_text(json.dumps(report, indent=2) + '\n')
            print(json.dumps(report, indent=2), flush=True)
    return 0 if report['success'] else 1


def copy_motion(config, archive):
    """Copy immutable-length snapshots of append-only daily event logs."""
    directory = str(Path(config['remote_directory']).parent / 'events')
    listing = subprocess.check_output(SSH + [config['host'],
        'find ' + shlex.quote(directory) + " -maxdepth 1 -type f -name '*.jsonl' -printf '%f\\t%s\\n'"],
        text=True, timeout=30)
    copied = 0
    for line in listing.splitlines():
        name, size = line.split('\t')
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}\.jsonl', name):
            continue
        size = int(size)
        if not 0 < size <= 32 * 1024 * 1024:
            raise RuntimeError('Unexpected motion log size')
        check_volume(config)
        dest_dir = archive / name[:10]
        if dest_dir.is_symlink():
            raise RuntimeError('Archive day is a symlink')
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / 'motion.jsonl'
        if dest.is_symlink():
            raise RuntimeError('Motion archive is a symlink')
        head = f'head -c {size} ' + shlex.quote(directory + '/' + name)
        payload = subprocess.check_output(SSH + [config['host'], head], timeout=30)
        expected = subprocess.check_output(SSH + [config['host'], head + ' | sha256sum'],
                                           text=True, timeout=30).split()[0]
        if len(payload) != size or hashlib.sha256(payload).hexdigest() != expected:
            raise RuntimeError('Motion snapshot changed during retrieval')
        for row in payload.splitlines():
            json.loads(row)
        if dest.exists():
            if dest.stat().st_size > len(payload) or not payload.startswith(dest.read_bytes()):
                raise RuntimeError('Motion archive differs; refusing to replace existing events')
            if dest.stat().st_size == size:
                continue
        if shutil.disk_usage(dest_dir).free < size + config['reserve_bytes']:
            raise RuntimeError('Archive reserve reached')
        temp = dest.with_suffix('.jsonl.part')
        if temp.is_symlink():
            raise RuntimeError('Motion temporary file is a symlink')
        with temp.open('wb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(dest)
        dest.with_suffix('.jsonl.sha256').write_text(expected + '  motion.jsonl\n')
        copied += 1
    return copied


if __name__ == '__main__':
    sys.exit(main())

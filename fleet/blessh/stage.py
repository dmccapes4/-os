#!/usr/bin/env python3
"""Build private, per-device offline bundles; never contact or modify a fleet device."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def host_key(address, known_hosts):
    result = subprocess.run(['ssh-keygen', '-F', address, '-f', str(known_hosts)],
                            text=True, capture_output=True, check=False)
    keys = {tuple(line.split()[1:3]) for line in result.stdout.splitlines()
            if not line.startswith('#') and len(line.split()) >= 3 and line.split()[1] == 'ssh-ed25519'}
    if len(keys) != 1:
        raise ValueError(f'{address}: need exactly one previously verified Ed25519 host key; enroll explicitly')
    return ' '.join(next(iter(keys)))


def build(inventory, output, cache, refresh=False):
    os.umask(0o077)
    if output.resolve().is_relative_to(REPO.resolve()):
        raise ValueError('Private deployment bundles must be staged outside the Git checkout')
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(output, 0o700)
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    upstream = json.loads((HERE / 'upstream.json').read_text())
    defaults = json.loads((HERE / 'peers.example.json').read_text())
    peers = inventory['peers']
    if not peers:
        raise ValueError('No enrolled peers')
    keys = output / 'private-identities'
    keys.mkdir(exist_ok=True, mode=0o700)
    for name, peer in peers.items():
        # Use the same name/user/radio validation as the runtime.
        if name not in defaults['peers']:
            raise ValueError('Add the fleet member to peers.example.json first: ' + name)
        if not re.fullmatch(r'ssh-ed25519 [A-Za-z0-9+/]+={0,3}', peer.get('host_key', '')):
            raise ValueError('Missing pinned host key: ' + name)
        key = keys / name
        if not key.exists():
            subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'fleet:' + name,
                            '-f', str(key)], check=True)
    public = {name: (keys / (name + '.pub')).read_text().strip() for name in peers}
    registry = {**defaults, 'peers': {name: defaults['peers'][name] for name in peers}}
    known = ''.join('fleet-' + name + ' ' + peer['host_key'] + '\n' for name, peer in peers.items())
    status = {}
    for name, peer in peers.items():
        arch = peer['architecture']
        if arch not in upstream['assets']:
            status[name] = {'state': 'blocked', 'reason': 'blessh 0.3.2 supports arm64/amd64; migrate 32-bit OS first'}
            continue
        asset = upstream['assets'][arch]
        package = cache / asset['file']
        if not package.exists():
            url = upstream['project'] + '/releases/download/' + upstream['tag'] + '/' + asset['file']
            with urllib.request.urlopen(url, timeout=60) as response, package.open('wb') as stream:
                shutil.copyfileobj(response, stream)
        if digest(package) != asset['sha256']:
            raise ValueError('Upstream package checksum mismatch: ' + str(package))
        bundle = output / name
        if bundle.exists() and not refresh:
            raise ValueError('Refusing to replace an existing bundle; choose a new output directory: ' + str(bundle))
        bundle.mkdir(mode=0o700, exist_ok=refresh)
        source = bundle / 'source'
        if source.exists():
            shutil.rmtree(source)
        for relative in ('fleet/blessh', 'fleet/pouch-photos', 'krotoa/photo_service/requests_queue.py',
                         'gadget/kali/gadget-adelaine', 'fleet/minnakht/fleet.py',
                         'fleet/adelaine/bin/adelaine-boot', 'fleet/adelaine/bin/adelaine-ctl',
                         'krotoa/network-rootfs/usr/local/sbin/krotoa-adelaine',
                         'gadget/handheld/scripts/.adelaine_lib.sh', 'gadget/handheld/scripts/adelaine.sh',
                         'gadget/handheld/scripts/adelaine_ble_cmd.py', 'gadget/handheld/menu/adelaine_photos.py',
                         'fleet/console/server.py'):
            src, dest = REPO / relative, source / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dest, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            else:
                shutil.copy2(src, dest)
        subprocess.run(['dpkg-deb', '-x', str(package), str(bundle / 'vendor')], check=True)
        enrollment = bundle / 'enrollment'
        enrollment.mkdir(mode=0o700, exist_ok=refresh)
        shutil.copyfile(keys / name, enrollment / 'identity')
        os.chmod(enrollment / 'identity', 0o600)
        (enrollment / 'peers.json').write_text(json.dumps(registry, indent=2) + '\n')
        (enrollment / 'known_hosts').write_text(known)
        # Every enrolled device gets its own private key, never another member's.
        (enrollment / 'authorized_keys').write_text('\n'.join(public.values()) + '\n')
        manifest = {'device': name, 'user': registry['peers'][name]['user'],
                    'radio_name': registry['peers'][name]['radio_name'], 'architecture': arch,
                    'host_key': peer['host_key'], 'upstream': upstream,
                    'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip(),
                    'source_is_working_tree': True,
                    'files': {str(p.relative_to(bundle)): digest(p) for p in sorted(bundle.rglob('*'))
                              if p.is_file() and p != bundle / 'manifest.json'}}
        (bundle / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        archive = output / (name + '.tar.gz')
        with tarfile.open(archive, 'w:gz') as tar:
            tar.add(bundle, arcname=name)
        os.chmod(archive, 0o600)
        status[name] = {'state': 'staged-not-deployed', 'bundle': str(archive), 'sha256': digest(archive)}
    (output / 'STAGING.json').write_text(json.dumps(status, indent=2) + '\n')
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cache', type=Path, default=Path.home() / '.cache/fleet-blessh')
    parser.add_argument('--refresh', action='store_true', help='Rebuild staged source/archives while retaining device identities')
    args = parser.parse_args()
    print(json.dumps(build(json.loads(args.inventory.read_text()), args.output, args.cache, args.refresh), indent=2))


if __name__ == '__main__':
    main()

"""Fleet SSH over upstream blessh. No IP fallback, pairing, or custom BLE protocol."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time

CONFIG = Path('/etc/fleet/peers.json')
MAX_IMAGE = 16 * 1024 * 1024
NAME = re.compile(r'[a-z0-9][a-z0-9-]{0,28}')


def registry(path=None):
    data = json.loads(Path(path or CONFIG).read_text())
    if data.get('version') != 1 or not isinstance(data.get('peers'), dict):
        raise ValueError('Invalid fleet registry')
    for name, peer in data['peers'].items():
        if not NAME.fullmatch(name) or not NAME.fullmatch(peer['radio_name']):
            raise ValueError('Invalid fleet name')
        if not re.fullmatch(r'[a-z_][a-z0-9_-]*', peer['user']):
            raise ValueError('Invalid fleet SSH user')
    return data


def scan(config=None):
    """Only display enrolled names. Discovery is a hint; SSH authenticates them."""
    data = config or registry()
    raw = bounded(['blessh', 'scan', '--format', 'json', '--timeout', '10'], 20, 65536)
    names = {p['radio_name']: name for name, p in data['peers'].items()}
    found = []
    for line in raw.splitlines():
        row = json.loads(line)
        name = names.get(row.get('name'))
        if name:
            found.append({'name': name, 'radio_name': row['name'], 'address': row['id'],
                          'rssi': row['rssi'], 'verified': False})
    return found


def ssh_args(name, config=None, terminal=False):
    data = config or registry()
    # Validate injected/test configuration as well as files.
    if not NAME.fullmatch(name) or name not in data['peers']:
        raise ValueError('Peer is not enrolled in the fleet')
    peer = data['peers'][name]
    if not NAME.fullmatch(peer['radio_name']) or not re.fullmatch(r'[a-z_][a-z0-9_-]*', peer['user']):
        raise ValueError('Invalid fleet peer')
    proxy = shlex.join(['/usr/bin/blessh', 'proxy', '--scan-timeout', '15', peer['radio_name']])
    return ['ssh', '-F', '/dev/null', '-i', data['identity_file'],
            '-o', 'IdentityAgent=none', '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
            '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no',
            '-o', 'GlobalKnownHostsFile=/dev/null', '-o', 'UserKnownHostsFile=' + data['known_hosts_file'],
            '-o', 'HostKeyAlias=fleet-' + name, '-o', 'ConnectTimeout=35',
            '-o', 'ServerAliveInterval=10', '-o', 'ServerAliveCountMax=2',
            '-o', 'ProxyCommand=' + proxy, '-tt' if terminal else '-T', peer['user'] + '@' + name]


def bounded(argv, timeout, limit, output=None):
    """Bound stdout/stderr and the whole process group, including the BLE proxy."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                start_new_session=True)
        try:
            deadline = time.monotonic() + timeout
            while True:
                if os.fstat(out.fileno()).st_size > limit or os.fstat(err.fileno()).st_size > 65536:
                    raise ValueError('Peer response exceeds configured limit')
                if proc.poll() is not None:
                    break
                if time.monotonic() >= deadline:
                    raise TimeoutError('BLE SSH operation timed out; writes are never automatically repeated')
                time.sleep(.02)
            if proc.returncode:
                err.seek(0)
                raise ConnectionError('BLE SSH failed: ' + err.read(4096).decode(errors='replace').strip())
            out.seek(0)
            if output is not None:
                while chunk := out.read(65536):
                    output.write(chunk)
                return None
            return out.read(limit + 1)
        finally:
            if proc.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()


class Camera:
    def __init__(self, peer='adelaine', config=None):
        self.peer, self.config = peer, config

    def command(self, *argv, timeout=60, limit=65536, output=None):
        # SSH executes one quoted remote command; values are never source code.
        args = ssh_args(self.peer, self.config) + [shlex.join(['/usr/local/bin/fleet-camera', *argv])]
        return bounded(args, timeout, limit, output)

    def json(self, *argv, timeout=60):
        value = json.loads(self.command(*argv, timeout=timeout))
        if not isinstance(value, dict):
            raise ValueError('Invalid camera response')
        return value

    def status(self):
        return self.json('status')

    def catalog(self, before=None):
        args = ['list'] + (['--before', image_id(before)] if before else [])
        value = self.json(*args)
        if not isinstance(value.get('ids'), list) or len(value['ids']) > 16 or not isinstance(value.get('more'), bool):
            raise ValueError('Invalid photo catalog')
        for ident in value['ids']:
            image_id(ident)
        return value

    def capture(self):
        # Exactly one invocation. A timeout/disconnect is an unknown result.
        try:
            return image_id(self.json('capture', timeout=65)['id'])
        except (ConnectionError, TimeoutError) as exc:
            raise RuntimeError('Capture result unknown; capture was not repeated') from exc

    def info(self, ident=None, thumbnail=False):
        args = ['info'] + ([image_id(ident)] if ident else []) + (['--thumbnail'] if thumbnail else [])
        value = self.json(*args)
        image_id(value.get('id'))
        if type(value.get('bytes')) is not int or not 0 < value['bytes'] <= MAX_IMAGE:
            raise ValueError('Image size exceeds transfer limit')
        if not isinstance(value.get('sha256'), str) or not re.fullmatch('[a-f0-9]{64}', value['sha256']):
            raise ValueError('Invalid image checksum')
        return value

    def retrieve(self, ident=None, output=None, thumbnail=False):
        meta = self.info(ident, thumbnail)
        destination = Path(output or Path.home() / 'adelaine-images' /
                           ('thumbnails' if thumbnail else 'originals') / (meta['id'] + '.jpg')).expanduser()
        destination.parent.mkdir(parents=True, exist_ok=True)
        # Unique temporary file: concurrent readers cannot overwrite one another.
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix='.' + destination.name + '-',
                                         delete=False) as stream:
            temporary = Path(stream.name)
            try:
                args = ['export', meta['id']] + (['--thumbnail'] if thumbnail else [])
                self.command(*args, timeout=180, limit=meta['bytes'], output=stream)
                stream.flush()
                os.fsync(stream.fileno())
                with temporary.open('rb') as check:
                    digest = hashlib.file_digest(check, 'sha256').hexdigest()
                if temporary.stat().st_size != meta['bytes'] or digest != meta['sha256']:
                    raise ValueError('Incomplete or changed image; existing file retained')
                temporary.replace(destination)
            finally:
                temporary.unlink(missing_ok=True)
        return destination


def image_id(value):
    if not isinstance(value, str) or not re.fullmatch('[1-9][0-9]{0,19}', value):
        raise ValueError('Invalid image ID')
    return value


def photo_main(argv=None):
    parser = argparse.ArgumentParser(description='Adelaine camera through authenticated blessh SSH')
    parser.add_argument('action', choices=['connect', 'status', 'list', 'capture', 'latest', 'thumbnail'], nargs='?', default='status')
    parser.add_argument('--id'); parser.add_argument('--before'); parser.add_argument('--output')
    parser.add_argument('--thumbnail', action='store_true'); parser.add_argument('--peer', default='adelaine')
    args = parser.parse_args(argv)
    camera = Camera(args.peer)
    if args.action in ('connect', 'status'):
        print(json.dumps(camera.status(), indent=2))
    elif args.action == 'list':
        print(json.dumps(camera.catalog(args.before), indent=2))
    else:
        ident = camera.capture() if args.action == 'capture' else args.id
        print(camera.retrieve(ident, args.output, args.thumbnail or args.action == 'thumbnail'))


def main():
    parser = argparse.ArgumentParser(description='Enrolled fleet peers over blessh; no network fallback')
    parser.add_argument('action', choices=['scan', 'ssh', 'exec', 'proxy'])
    parser.add_argument('peer', nargs='?'); parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action == 'scan':
        print(json.dumps(scan(), indent=2)); return
    if args.action == 'proxy':
        peer = registry()['peers'][args.peer]
        os.execvp('blessh', ['blessh', 'proxy', '--scan-timeout', '15', peer['radio_name']])
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    argv = ssh_args(args.peer, terminal=args.action == 'ssh')
    if command:
        argv += [shlex.join(command)]
    os.execvp(argv[0], argv)


if __name__ == '__main__':
    main()

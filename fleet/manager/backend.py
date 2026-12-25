"""Inspectable install/recovery operations over explicit authenticated transports."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import tarfile
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
NAME = re.compile('[a-z0-9][a-z0-9-]{0,28}')
PHASES = {'preflight', 'prepare', 'probe', 'activate', 'retire', 'rollback'}
ACTIONS = ['status', 'deliver', 'preflight', 'prepare', 'probe', 'activate', 'retire',
           'rollback', 'catalog', 'thumbnail', 'latest', 'capture', 'relay-status', 'relay-restart']
ACTIONS.append('terminal')
WRITES = {'deliver', 'prepare', 'activate', 'retire', 'rollback', 'capture', 'relay-restart'}


def configuration(path):
    value = json.loads(Path(path).read_text())
    for name, peer in value['devices'].items():
        if not NAME.fullmatch(name):
            raise ValueError('Invalid device name')
        if not re.fullmatch('[a-z_][a-z0-9_-]*', peer['user']):
            raise ValueError('Invalid SSH user')
        if not re.fullmatch('[a-zA-Z0-9_.:-]+', peer['maintenance_host']):
            raise ValueError('Invalid maintenance host')
    return value


def check_archive(path, peer):
    """Verify the exact file manifest before sending any executable or credentials."""
    with tarfile.open(path) as archive:
        files = {}
        for member in archive:
            parts = Path(member.name).parts
            if not parts or parts[0] != peer or '..' in parts or member.name.startswith('/'):
                raise ValueError('Unexpected archive path')
            if not (member.isdir() or member.isfile()):
                raise ValueError('Links and special files are not accepted in installers')
            if member.isfile():
                if member.size > 64 * 1024 * 1024:
                    raise ValueError('Installer file exceeds limit')
                name = '/'.join(parts[1:])
                if name in files:
                    raise ValueError('Duplicate installer path')
                files[name] = member
        if sum(m.size for m in files.values()) > 256 * 1024 * 1024:
            raise ValueError('Installer exceeds size limit')
        manifest = json.load(archive.extractfile(files.pop('manifest.json')))
        if manifest['device'] != peer or set(files) != set(manifest['files']):
            raise ValueError('Installer identity or manifest mismatch')
        for name, member in files.items():
            with archive.extractfile(member) as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != manifest['files'][name]:
                    raise ValueError('Installer checksum mismatch: ' + name)
        return manifest


class Manager:
    def __init__(self, config, bundles, state=None):
        self.config, self.bundles = config, Path(bundles).expanduser()
        self.state = Path(state or Path.home() / '.local/state/fleet-manager')
        self.cancelled = threading.Event()

    def ssh(self, peer, transport):
        if peer not in self.config['devices']:
            raise ValueError('Unknown fleet device')
        if transport == 'ble':
            from fleet_ssh import ssh_args
            return ssh_args(peer)
        if transport != 'maintenance':
            raise ValueError('Choose BLE or the explicit USB/LAN maintenance connection')
        value = self.config['devices'][peer]
        return ['ssh', '-F', '/dev/null', '-i', os.path.expanduser(value['identity_file']),
                '-o', 'IdentityAgent=none', '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
                '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no',
                '-o', 'ConnectTimeout=8', '-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=2',
                '-o', 'UserKnownHostsFile=' + os.path.expanduser(value['known_hosts_file']),
                '-o', 'HostKeyAlias=' + value.get('host_key_alias', value['maintenance_host']),
                '-T', value['user'] + '@' + value['maintenance_host']]

    def receipt(self, peer):
        return self.state / (peer + '-delivery.json')

    def remote_path(self, peer):
        value = json.loads(self.receipt(peer).read_text())
        path = value['path']
        if not re.fullmatch(r'\.local/state/fleet-installer/[a-f0-9]{16}/' + re.escape(peer), path):
            raise ValueError('Invalid delivery receipt')
        return path

    def plan(self, peer, action, transport):
        if action not in ACTIONS:
            raise ValueError('Unknown operation')
        base = self.ssh(peer, transport)
        if action == 'probe' and peer == 'adelaine':
            raise ValueError('Run the Adelaine camera probe from Pouch, not from Adelaine itself')
        if action == 'terminal':
            return {'device':peer, 'transport':transport, 'action':action,
                    'argv':['-tt' if value == '-T' else value for value in base]}
        if action == 'deliver':
            manifest = check_archive(self.bundles / (peer + '.tar.gz'), peer)
            return {'device': peer, 'transport': transport, 'action': action,
                    'architecture': manifest['architecture'], 'changes': 'Copy verified installer into the login account; no activation'}
        if action in PHASES:
            path = self.remote_path(peer) + '/source/fleet/blessh/target.py'
            # BLE may log in as an ordinary fleet user; root actions use that
            # account's existing noninteractive sudo policy, never a password.
            user = self.config['devices'][peer]['user'] if transport == 'maintenance' else None
            if transport == 'ble':
                from fleet_ssh import registry
                user = registry()['peers'][peer]['user']
            command = ([] if user == 'root' else ['sudo', '-n']) + ['python3', path, action]
        elif action == 'status':
            command = ['sh', '-c', 'hostname; uname -m; getconf LONG_BIT; command -v blessh || true; systemctl is-active blessh-server pouch-photos 2>/dev/null || true']
        elif action.startswith('relay-'):
            command = (['systemctl', '--no-pager', 'status', 'pouch-photos.service'] if action == 'relay-status'
                       else ['sudo', '-n', 'systemctl', 'restart', 'pouch-photos.service'])
            if self.config['devices'][peer]['user'] == 'root' and transport == 'maintenance' and action == 'relay-restart':
                command = command[2:]
        else:
            command = ['/usr/local/bin/fleet-camera', {'catalog':'list', 'thumbnail':'info', 'latest':'info'}.get(action, action)]
            if action == 'thumbnail':
                command.append('--thumbnail')
        return {'device': peer, 'transport': transport, 'action': action, 'argv': base + [shlex.join(command)]}

    def execute(self, argv, log, stdin=None, timeout=300):
        # Output is spooled/bounded; there is never a shell on the manager host.
        with tempfile.TemporaryFile() as out:
            proc = subprocess.Popen(argv, stdin=stdin or subprocess.DEVNULL,
                                    stdout=out, stderr=out, start_new_session=True)
            start, offset = time.monotonic(), 0
            try:
                while True:
                    size = os.fstat(out.fileno()).st_size
                    if size > 2 * 1024 * 1024:
                        raise RuntimeError('Operation log exceeded 2 MiB')
                    if size > offset:
                        log(os.pread(out.fileno(), size-offset, offset).decode(errors='replace'))
                        offset = size
                    if self.cancelled.is_set():
                        raise RuntimeError('Cancelled. Check device status before repeating a write.')
                    if proc.poll() is not None:
                        if proc.returncode:
                            raise RuntimeError(f'Operation failed (exit {proc.returncode}); no alternate transport or retry attempted')
                        return
                    if time.monotonic() - start > timeout:
                        raise TimeoutError('Operation deadline exceeded; inspect status before retrying')
                    time.sleep(.05)
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try: proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL); proc.wait()

    def run(self, peer, action, transport, log=print):
        self.cancelled.clear()
        plan = self.plan(peer, action, transport)
        log(json.dumps({k:v for k,v in plan.items() if k != 'argv'}, indent=2) + '\n')
        if action == 'terminal':
            terminal = shutil.which('x-terminal-emulator') or shutil.which('xterm')
            if not terminal:
                raise RuntimeError('Install xterm for GUI terminals, or run fleet ssh DEVICE from a terminal')
            subprocess.Popen([terminal, '-e', *plan['argv']], start_new_session=True)
            log('Terminal opened.\n')
        elif action in ('thumbnail', 'latest'):
            from fleet_ssh import Camera, bounded
            camera = Camera(peer)
            def command(*argv, timeout=60, limit=65536, output=None):
                remote = shlex.join(['/usr/local/bin/fleet-camera', *argv])
                return bounded(self.ssh(peer, transport) + [remote], timeout, limit, output)
            camera.command = command
            folder = self.state / 'images' / peer
            info = camera.info(thumbnail=action == 'thumbnail')
            path = folder / (info['id'] + ('-preview.jpg' if action == 'thumbnail' else '.jpg'))
            self.last_image = camera.retrieve(info['id'], path, action == 'thumbnail')
            log('Verified JPEG saved: ' + str(self.last_image) + '\n')
        elif action == 'deliver':
            path = self.bundles / (peer + '.tar.gz')
            with path.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            directory = '.local/state/fleet-installer/' + digest[:16]
            remote = directory + '/bundle.tar.gz'
            command = f'umask 077; mkdir -p {shlex.quote(directory)} && cat > {shlex.quote(remote)}'
            with path.open('rb') as stream:
                self.execute(self.ssh(peer, transport) + [command], log, stdin=stream)
            # No extraction as root. Python validates the archive again and
            # extracts into the unprivileged account's new private directory.
            script = ('import tarfile,pathlib; p=pathlib.Path(' + repr(directory) + '); '
                      't=tarfile.open(p/"bundle.tar.gz"); '
                      'assert all((m.isfile() or m.isdir()) and not m.name.startswith("/") '
                      'and ".." not in pathlib.Path(m.name).parts for m in t); '
                      't.extractall(p, filter="data")')
            self.execute(self.ssh(peer, transport) + [shlex.join(['python3','-c',script])], log)
            self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
            receipt = self.receipt(peer)
            receipt.write_text(json.dumps({'path':directory+'/'+peer,'sha256':digest})+'\n')
            receipt.chmod(0o600)
            log('Delivered. Run preflight, then prepare. Nothing activated.\n')
        else:
            self.execute(plan['argv'], log, timeout=300)

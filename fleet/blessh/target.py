#!/usr/bin/env python3
"""Run on a target after trusted delivery: prepare, probe, activate, or rollback."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import pwd
import shutil
import subprocess
import sys
import tempfile

BASE = Path('/opt/fleet-blessh')


def copy(src, dest, mode=0o644):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    dest.chmod(mode)


def run(*args):
    subprocess.run(args, check=True)


def sshd_config(user):
    return ('# BLE-only fleet policy; network SSH configuration is untouched.\n'
            'SetEnv BLESSH=1\nUsePAM yes\nPubkeyAuthentication yes\n'
            'AuthenticationMethods publickey\nPasswordAuthentication no\n'
            'KbdInteractiveAuthentication no\nHostbasedAuthentication no\n'
            'GSSAPIAuthentication no\nPermitEmptyPasswords no\n'
            'PermitRootLogin prohibit-password\nAuthorizedKeysFile /etc/fleet/authorized_keys/%u\n'
            'AuthorizedKeysCommand none\nTrustedUserCAKeys none\n'
            f'AllowUsers {user}\n'
            'HostKey /etc/ssh/ssh_host_ed25519_key\nLoginGraceTime 30\nMaxAuthTries 3\n'
            'PermitUserEnvironment no\nLogLevel VERBOSE\nSubsystem sftp internal-sftp\n')


def verify(bundle, manifest):
    actual = {str(path.relative_to(bundle)) for path in bundle.rglob('*')
              if (path.is_file() or path.is_symlink()) and path != bundle / 'manifest.json'}
    if actual != set(manifest['files']):
        raise ValueError('Bundle contains missing or unexpected files')
    for relative, expected in manifest['files'].items():
        path = bundle / relative
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(bundle.resolve()):
            raise ValueError('Invalid bundle path: ' + relative)
        with path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
                raise ValueError('Bundle checksum mismatch: ' + relative)


def preflight(bundle, manifest):
    verify(bundle, manifest)
    if sys.version_info < (3, 11):
        raise ValueError('Python 3.11 or later is required')
    actual = {'aarch64': 'arm64', 'x86_64': 'amd64'}.get(platform.machine())
    if actual != manifest['architecture'] or platform.architecture()[0] != '64bit':
        raise ValueError('Wrong/unsupported OS architecture; no files changed')
    key = ' '.join(Path('/etc/ssh/ssh_host_ed25519_key.pub').read_text().split()[:2])
    if key != manifest['host_key']:
        raise ValueError('Device host key does not match enrollment; no files changed')
    pwd.getpwnam(manifest['user'])
    for binary in ('ssh', '/usr/sbin/sshd', 'systemctl', 'systemd-sysusers', 'bluetoothctl'):
        if shutil.which(binary) is None:
            raise ValueError('Missing target dependency: ' + binary)
    run(str(bundle / 'vendor/usr/bin/blessh'), '--version')


def prepare(bundle, manifest):
    preflight(bundle, manifest)
    if BASE.exists() and (BASE / 'prepared.json').exists():
        raise ValueError('A migration is already prepared; inspect or rollback it before replacing')
    BASE.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix='backup-', dir=BASE))
    # Record exactly what this migration changes so rollback is concrete.
    paths = ['/etc/default/blessh', '/etc/blessh/sshd_config', '/etc/fleet', '/usr/bin/blessh',
             '/usr/lib/blessh/eatt-off', '/usr/lib/sysusers.d/blessh.conf',
             '/usr/share/dbus-1/system.d/blessh.conf', '/usr/local/bin/fleet',
             '/usr/local/bin/fleet-camera', '/usr/local/bin/fleet-photos',
             '/usr/local/bin/gadget-adelaine', '/usr/local/bin/pouch-adelaine',
             '/usr/local/bin/pouch-photos', '/etc/pouch-photos/config.json',
             '/usr/local/lib/pouch-photos/requests_queue.py', '/opt/fleet-blessh/current',
             '/opt/minnakht/fleet.py', '/usr/local/sbin/krotoa-adelaine',
             '/usr/share/doc/blessh/copyright', '/etc/systemd/system/pouch-photos.service',
             '/usr/local/sbin/adelaine-boot', '/usr/local/sbin/adelaine-ctl',
             '/etc/systemd/system/adelaine-ble.service', '/etc/systemd/system/fleet-ble-terminal.service']
    units = list((bundle / 'vendor').glob('**/systemd/system/blessh-*'))
    paths += ['/etc/systemd/system/' + p.name for p in units if p.is_file()]
    state = {'manifest': manifest, 'paths': {}, 'legacy_services': {}}
    show = subprocess.run(['bluetoothctl', 'show'], capture_output=True, text=True, check=True).stdout
    import re
    state['radio'] = dict(re.findall(r'(Discoverable|Pairable): (yes|no)', show))
    alias = re.search(r'^\s*Alias: (.+)$', show, re.M)
    state['radio_alias'] = alias[1] if alias else None
    for name in ('adelaine-ble.service', 'fleet-ble-terminal.service', 'pouch-photos.service',
                 'blessh-server.service', 'blessh-session.socket'):
        state['legacy_services'][name] = {
            action: subprocess.run(['systemctl', action, name], capture_output=True, text=True).returncode == 0
            for action in ('is-active', 'is-enabled')}
    for index, name in enumerate(paths):
        path, saved = Path(name), backup / str(index)
        state['paths'][name] = {'saved': str(saved), 'exists': path.exists() or path.is_symlink()}
        if path.is_symlink():
            state['paths'][name]['symlink'] = os.readlink(path)
        elif path.is_dir():
            shutil.copytree(path, saved)
        elif path.exists():
            shutil.copy2(path, saved)
        if path.exists():
            members = [path, *path.rglob('*')] if path.is_dir() else [path]
            state['paths'][name]['owners'] = {str(p.relative_to(path)) if p != path else '.':
                                             [p.lstat().st_uid, p.lstat().st_gid] for p in members}
    (BASE / 'prepared.json').write_text(json.dumps(state, indent=2) + '\n')
    (BASE / 'prepared.json').chmod(0o600)
    release = BASE / 'releases' / hashlib.sha256(json.dumps(manifest['files'], sort_keys=True).encode()).hexdigest()[:16]
    release.parent.mkdir(parents=True, exist_ok=True)
    if release.exists():
        raise ValueError('Release already exists')
    shutil.copytree(bundle / 'source', release)
    # Source is public code. Private bundle directory modes must not prevent the
    # unprivileged Pouch relay from importing it; enrollment keys are separate.
    for directory, dirs, files in os.walk(release):
        Path(directory).chmod(0o755)
        for name in files:
            (Path(directory) / name).chmod(0o644)
    # Upstream executable, units, sysuser, D-Bus policy and EATT helper are unchanged.
    vendor = bundle / 'vendor'
    for relative, dest, mode in (
        ('usr/bin/blessh', '/usr/bin/blessh', 0o755),
        ('usr/lib/blessh/eatt-off', '/usr/lib/blessh/eatt-off', 0o755),
        ('usr/lib/sysusers.d/blessh.conf', '/usr/lib/sysusers.d/blessh.conf', 0o644),
        ('usr/share/doc/blessh/copyright', '/usr/share/doc/blessh/copyright', 0o644),
        ('usr/share/dbus-1/system.d/blessh.conf', '/usr/share/dbus-1/system.d/blessh.conf', 0o644)):
        copy(vendor / relative, dest, mode)
    for path in units:
        if path.is_file():
            copy(path, '/etc/systemd/system/' + path.name)
    run('systemd-sysusers', '/usr/lib/sysusers.d/blessh.conf')
    enrollment = bundle / 'enrollment'
    for name, mode in (('identity', 0o600), ('peers.json', 0o644), ('known_hosts', 0o644)):
        copy(enrollment / name, '/etc/fleet/' + name, mode)
    account = pwd.getpwnam(manifest['user'])
    os.chown('/etc/fleet/identity', account.pw_uid, account.pw_gid)
    copy(enrollment / 'authorized_keys', '/etc/fleet/authorized_keys/' + manifest['user'])
    Path('/etc/blessh').mkdir(exist_ok=True)
    Path('/etc/blessh/sshd_config').write_text(sshd_config(manifest['user']))
    Path('/etc/default/blessh').write_text('BLESSH_ARGS="--name ' + manifest['radio_name'] + ' --max-sessions 4"\n')
    current = BASE / 'current'
    if current.is_symlink():
        current.unlink()
    current.symlink_to(release, target_is_directory=True)
    for name in ('fleet', 'fleet-camera', 'fleet-photos'):
        copy(release / 'fleet/blessh' / name, '/usr/local/bin/' + name, 0o755)
    run('/usr/sbin/sshd', '-t', '-f', '/etc/blessh/sshd_config')
    run('systemctl', 'daemon-reload')
    run('systemctl', 'reload', 'dbus')
    run('systemctl', 'enable', '--now', 'blessh-session.socket', 'blessh-server.service')
    # Legacy transports/phone relay remain working during this phase.
    state['release'] = str(release)
    (BASE / 'prepared.json').write_text(json.dumps(state, indent=2) + '\n')
    print('Prepared blessh alongside legacy services. Run probe on the client before activate.')


def probe():
    sys.path.insert(0, str(BASE / 'current/fleet/blessh'))
    from fleet_ssh import Camera
    status = Camera().status()
    if status.get('transport') != 'blessh':
        raise ValueError('Wrong camera transport')
    Camera().catalog()
    receipt = {'at': __import__('time').time(), 'peer': 'adelaine', 'status': status}
    (BASE / 'probe.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt, indent=2))


def activate():
    state = json.loads((BASE / 'prepared.json').read_text())
    manifest = state['manifest']
    source = Path(state['release'])
    if manifest['device'] == 'adelaine':
        for name in ('adelaine-boot', 'adelaine-ctl'):
            if Path('/usr/local/sbin', name).exists():
                copy(source / 'fleet/adelaine/bin' / name, '/usr/local/sbin/' + name, 0o755)
    if manifest['device'] == 'kangaroo-pouch':
        receipt = json.loads((BASE / 'probe.json').read_text())
        if receipt['at'] < __import__('time').time() - 600:
            raise ValueError('A successful recent blessh camera probe is required')
        # Do not interrupt an accepted capture or discard a durable relay job.
        if Path('/var/lib/pouch-photos/pending.json').exists():
            raise ValueError('Relay has a pending job; let it finish before activation')
        run('systemctl', 'stop', 'pouch-photos.service')
        if Path('/var/lib/pouch-photos/pending.json').exists():
            run('systemctl', 'start', 'pouch-photos.service')
            raise ValueError('A job arrived during activation; old relay restored')
        for name in ('pouch-photos', 'pouch-adelaine'):
            copy(source / 'fleet/pouch-photos' / name, '/usr/local/bin/' + name, 0o755)
        copy(source / 'fleet/pouch-photos/pouch-photos.service', '/etc/systemd/system/pouch-photos.service')
        copy(source / 'krotoa/photo_service/requests_queue.py', '/usr/local/lib/pouch-photos/requests_queue.py')
        config = Path('/etc/pouch-photos/config.json')
        settings = json.loads(config.read_text())
        settings['camera_peer'] = 'adelaine'
        config.write_text(json.dumps(settings, indent=2) + '\n')
        run('systemctl', 'daemon-reload')
        run('systemctl', 'restart', 'pouch-photos.service')
        run('systemctl', 'is-active', '--quiet', 'pouch-photos.service')
    if manifest['device'] == 'gadget':
        copy(source / 'gadget/kali/gadget-adelaine', '/usr/local/bin/gadget-adelaine', 0o755)
    if manifest['device'] == 'minnakht':
        copy(source / 'fleet/minnakht/fleet.py', '/opt/minnakht/fleet.py')
    if manifest['device'] == 'krotoa':
        copy(source / 'krotoa/network-rootfs/usr/local/sbin/krotoa-adelaine', '/usr/local/sbin/krotoa-adelaine', 0o755)
    print('New clients activated. Retire legacy only after both ends pass the live transfer test.')
    (BASE / 'activated').write_text('blessh\n')


def retire():
    # Separate from prepare/activate: never remove the only working field channel first.
    if not (BASE / 'activated').exists():
        raise ValueError('Activate and verify the new transport before retiring legacy')
    run('systemctl', 'is-active', '--quiet', 'blessh-server.service')
    manifest = json.loads((BASE / 'prepared.json').read_text())['manifest']
    run('bluetoothctl', 'system-alias', manifest['radio_name'])
    for unit in ('adelaine-ble.service', 'fleet-ble-terminal.service'):
        subprocess.run(['systemctl', 'disable', '--now', unit], check=False)
        # Mask even locally installed units so an old boot helper cannot revive
        # the unauthenticated GATT endpoint. Prepare saved the original entries.
        path = Path('/etc/systemd/system') / unit
        if path.exists() or path.is_symlink():
            path.unlink()
        path.symlink_to('/dev/null')
    run('systemctl', 'daemon-reload')
    run('bluetoothctl', 'discoverable', 'off')
    run('bluetoothctl', 'pairable', 'off')
    print('Legacy BLE advertisements retired; existing keyboard bonds were retained.')


def rollback():
    state = json.loads((BASE / 'prepared.json').read_text())
    subprocess.run(['systemctl', 'stop', 'pouch-photos.service'], check=False)
    subprocess.run(['systemctl', 'disable', '--now', 'blessh-server.service', 'blessh-session.socket'], check=False)
    for name, record in state['paths'].items():
        path = Path(name)
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
        if record['exists']:
            path.parent.mkdir(parents=True, exist_ok=True)
            if 'symlink' in record:
                path.symlink_to(record['symlink'])
            elif Path(record['saved']).is_dir():
                shutil.copytree(record['saved'], path)
            else:
                shutil.copy2(record['saved'], path)
            for relative, owner in record.get('owners', {}).items():
                os.lchown(path if relative == '.' else path / relative, *owner)
    run('systemctl', 'daemon-reload')
    run('systemctl', 'reload', 'dbus')
    for setting, value in state.get('radio', {}).items():
        run('bluetoothctl', setting.lower(), 'on' if value == 'yes' else 'off')
    if state.get('radio_alias'):
        run('bluetoothctl', 'system-alias', state['radio_alias'])
    for unit, previous in state['legacy_services'].items():
        if previous['is-enabled']:
            run('systemctl', 'enable', unit)
        if previous['is-active']:
            run('systemctl', 'restart', unit)
    print('Previous clients, enrollment and services restored. Staged source and backups retained.')
    (BASE / 'activated').unlink(missing_ok=True)
    (BASE / 'probe.json').unlink(missing_ok=True)
    (BASE / 'prepared.json').rename(BASE / 'rolled-back.json')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['preflight', 'prepare', 'probe', 'activate', 'retire', 'rollback'])
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit('Run this target script as root on the enrolled device')
    os.umask(0o022)
    if args.action in ('prepare', 'preflight'):
        bundle = Path(__file__).resolve().parents[3]
        manifest = json.loads((bundle / 'manifest.json').read_text())
        (prepare if args.action == 'prepare' else preflight)(bundle, manifest)
    else:
        globals()[args.action]()


if __name__ == '__main__':
    main()

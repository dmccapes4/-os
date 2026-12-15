#!/usr/bin/env python3
"""Install the verified engine/project onto Krotoa without flashing or overwriting work."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SSH = ['-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8', '-o', 'ServerAliveInterval=5',
       '-o', 'ServerAliveCountMax=3', '-o', 'StrictHostKeyChecking=yes', '-o',
       f'UserKnownHostsFile={ROOT}/artifacts/installation/bookworm-known-hosts-20261208']
HOST = 'root@172.16.43.1'
STAGE = '/var/lib/krotoa/godot/staging-4.3'
GUARD = r'''set -eu
test "$(tr -d '\000' </sys/firmware/devicetree/base/serial-number)" = ZL8324ZNRK
test "$(blkid -s PARTUUID -o value "$(findmnt -nro SOURCE /)")" = ca656aaf-7ddd-7711-dcdd-50735f45bdf1
test "$(uname -m)" = aarch64
id dylan >/dev/null
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', action='store_true', help='Install on the connected, verified phone')
    args = parser.parse_args()
    bundle = ROOT / 'artifacts/godot-workbench-4.3'
    manifest = json.loads((bundle / 'manifest.json').read_text())
    if manifest['architecture'] != 'aarch64' or manifest['engine_version'] != '4.3.stable.official':
        raise SystemExit('Unexpected engine manifest')
    if set(manifest['files']) != {'godot', 'solar_system_explorer.tar'}:
        raise SystemExit('Unexpected bundle contents')
    for name, entry in manifest['files'].items():
        path = bundle / name
        with path.open('rb') as f:
            digest = hashlib.file_digest(f, 'sha256').hexdigest()
        if digest != entry['sha256'] or path.stat().st_size != entry['bytes']:
            raise SystemExit(f'Bundle checksum mismatch: {name}')
    print('Verified Godot ARM64 and editable project bundle.', flush=True)
    if not args.install:
        print('Validation only. Add --install when Krotoa is connected.')
        return
    preflight = GUARD + r'''
test ! -e /home/dylan/dev/solar_system_explorer || { echo 'Project already exists; preserving your work. Update it from Terminal.' >&2; exit 1; }
test ! -e /opt/godot/4.3-stable || { echo 'Engine release already exists; nothing overwritten.' >&2; exit 1; }
test ! -e /opt/godot/godot && test ! -L /opt/godot/godot || { echo 'Engine link already exists; preserving it.' >&2; exit 1; }
python3 - <<'CHECK'
import shutil
assert shutil.disk_usage('/').free >= 2*1024**3, 'Need 2 GiB free for staging, project and initial imports'
CHECK
install -d -m700 /var/lib/krotoa/godot/staging-4.3
'''
    subprocess.run(['ssh', *SSH, HOST, 'sh', '-s'], input=preflight, text=True, check=True)
    subprocess.run(['scp', *SSH, str(bundle/'manifest.json'), str(bundle/'godot'),
                    str(bundle/'solar_system_explorer.tar'), HOST+':'+STAGE+'/'], check=True)
    install = GUARD + r'''
python3 - <<'INSTALL'
import datetime, hashlib, json, os, pathlib, pwd, shutil, subprocess, tarfile, tempfile
stage = pathlib.Path('/var/lib/krotoa/godot/staging-4.3')
manifest = json.loads((stage/'manifest.json').read_text())
for name, entry in manifest['files'].items():
    with (stage/name).open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    assert digest == entry['sha256'], name
    assert (stage/name).stat().st_size == entry['bytes'], name
engine = stage/'godot'
engine.chmod(0o755)
version = subprocess.check_output([str(engine), '--headless', '--version'], text=True, timeout=30).strip()
assert version.startswith('4.3.stable.official.'), version
user = pwd.getpwnam('dylan')
dev = pathlib.Path(user.pw_dir)/'dev'
dev.mkdir(exist_ok=True)
os.chown(dev, user.pw_uid, user.pw_gid)
project = dev/'solar_system_explorer'
assert not project.exists(), 'Project appeared during transfer; preserving it'
release = pathlib.Path('/opt/godot/4.3-stable')
assert not release.exists(), 'Engine appeared during transfer; preserving it'
link = release.parent/'godot'
assert not link.exists() and not link.is_symlink(), 'Existing engine link preserved'
temp = pathlib.Path(tempfile.mkdtemp(prefix='.solar-install-', dir=dev))
try:
    with tarfile.open(stage/'solar_system_explorer.tar') as archive:
        members = archive.getmembers()
        for member in members:
            path = pathlib.PurePosixPath(member.name)
            assert path.parts and path.parts[0] == 'solar_system_explorer'
            assert not path.is_absolute() and '..' not in path.parts
            assert member.isfile() or member.isdir(), 'Links and devices are not permitted'
        # Extract only ordinary source/assets. Do not trust archive ownership or modes.
        for member in members:
            target = temp/member.name
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(member) as source, target.open('xb') as output:
                    shutil.copyfileobj(source, output)
                target.chmod(0o755 if member.mode & 0o111 else 0o644)
    assert (temp/'solar_system_explorer/project.godot').is_file()
    for path in temp.rglob('*'):
        os.chown(path, user.pw_uid, user.pw_gid)
    release.mkdir(parents=True)
    os.replace(engine, release/'godot')
    os.rename(temp/'solar_system_explorer', project)
    link.symlink_to('4.3-stable/godot')
finally:
    shutil.rmtree(temp)
manifest.update(device_installed=True, installed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                device_version=version, project_destination=str(project),
                note='Files verified and installed; graphics/touch performance requires on-device testing.')
with (stage.parent/'first-import.log').open('w') as log:
    try:
        imported = subprocess.run(['runuser', '-u', 'dylan', '--', str(release/'godot'),
            '--headless', '--editor', '--import', '--rendering-method', 'gl_compatibility',
            '--path', str(project)], stdout=log, stderr=subprocess.STDOUT, timeout=600)
        manifest['import_returncode'] = imported.returncode
    except subprocess.TimeoutExpired:
        manifest['import_returncode'] = 'timeout'
import_log = (stage.parent/'first-import.log').read_text()
manifest['import_passed'] = manifest['import_returncode'] == 0 and 'ERROR:' not in import_log
receipt = stage.parent/'installed-4.3.json'
receipt.write_text(json.dumps(manifest, indent=2)+'\n')
os.sync()
# The project and engine are installed; retain the small receipt, not a duplicate archive.
(stage/'solar_system_explorer.tar').unlink()
print(json.dumps(manifest, indent=2))
if not manifest['import_passed']:
    print('Project files installed, but first import needs attention; see /var/lib/krotoa/godot/first-import.log')
    raise SystemExit(1)
INSTALL
'''
    result = subprocess.run(['ssh', *SSH, HOST, 'sh', '-s'], input=install, text=True,
                            stdout=subprocess.PIPE, check=True)
    (bundle/'device-installation.log').write_text(result.stdout)
    print(result.stdout)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Assemble the local base image after debootstrap completes; no device IO."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

w = Path('/work')
r = w / 'build/rootfs'
config = json.loads((w / 'config/build.json').read_text())
out = w / 'artifacts' / config['base_release']
assert Path('/.dockerenv').exists() and os.getuid() == 0
assert (w / 'evidence/base-build/packages.tsv').exists()
assert not os.path.ismount(r / 'dev'), 'Wait for builder cleanup before finalizing'
assert not out.exists(), 'Preserve previous candidate; choose a new release directory'
out.mkdir(parents=True)

def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

reference = json.loads((w / 'config/reference_inputs.json').read_text())
for item in reference['files']:
    assert sha(w / item['file']) == item['sha256'], item['file']
hardware = json.loads((w / 'config/hardware_inputs.json').read_text())
for item in hardware['files']:
    src = w / 'artifacts/reference/hardware' / item['path']
    assert sha(src) == item['sha256'], src
    dst = r / item['path']
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    os.chown(dst, 0, 0)

shutil.copytree(w / 'rootfs', r, dirs_exist_ok=True)
(r / 'usr/local/sbin/krotoa-usb').chmod(0o755)
(r / 'usr/local/sbin/krotoa-bluetooth-address').chmod(0o755)
(r / 'boot/dtbs').mkdir(parents=True, exist_ok=True)
for name in ('vmlinuz.gz', 'kernel.config'):
    shutil.copy2(w / 'artifacts/reference' / name, r / 'boot' / name)
for name in ('sm6225-motorola-fogona-icnl9916c.dtb', 'sm6225-motorola-fogona-icnl9916c-rt9426a.dtb'):
    shutil.copy2(w / 'artifacts/reference' / name, r / 'boot/dtbs' / name)
board = w / 'artifacts' / config['board_release']
board_manifest = json.loads((board / 'manifest.json').read_text())
dtb = board / 'sm6225-motorola-fogona-krotoa.dtb'
assert sha(dtb) == board_manifest['files'][dtb.name]['sha256']
shutil.copy2(dtb, r / 'boot/dtbs' / dtb.name)
# Compatibility path for the currently installed U-Boot, as well as the new
# dedicated Krotoa boot configuration. Both resolve to the same verified tree.
shutil.copy2(dtb, r / 'boot/dtbs/sm6225-motorola-fogona-icnl9916c.dtb')
(r / 'etc/hostname').write_text('krotoa\n')
(r / 'etc/hosts').write_text('127.0.0.1 localhost\n127.0.1.1 krotoa\n::1 localhost ip6-localhost\n')
(r / 'etc/fstab').write_text('LABEL=KROTOA_ROOT / ext4 defaults,noatime 0 1\n')
(r / 'etc/resolv.conf').write_text('# Network-specific DNS is configured after hardware validation.\n')
(r / 'etc/krotoa-build-id').write_text(config['base_release'] + '\nDebian Bookworm ARM64; recovered fogona kernel\n')
(r / 'etc/issue').write_text('Krotoa — Debian Bookworm\nUSB maintenance: 172.16.43.1\n\n')
sshdir = r / 'root/.ssh'
sshdir.mkdir(mode=0o700, exist_ok=True)
key_path = os.environ.get('KROTOA_SSH_PUBKEY_FILE')
if not key_path:
    raise SystemExit('Set KROTOA_SSH_PUBKEY_FILE to the current Krotoa operator public key')
key = Path(key_path)
if not key.is_file():
    raise SystemExit(f'Krotoa operator key not found: {key}')
shutil.copyfile(key, sshdir / 'authorized_keys')
(sshdir / 'authorized_keys').chmod(0o600)
enabled = r / 'etc/systemd/system/multi-user.target.wants'
enabled.mkdir(parents=True, exist_ok=True)
for name in ('krotoa-usb.service', 'krotoa-ssh-keys.service'):
    link = enabled / name
    if not link.is_symlink():
        link.symlink_to('/etc/systemd/system/' + name)
ssh_link = enabled / 'ssh.service'
if not ssh_link.is_symlink():
    ssh_link.symlink_to('/lib/systemd/system/ssh.service')
logind_link = enabled / 'systemd-logind.service'
if not logind_link.is_symlink():
    logind_link.symlink_to('/lib/systemd/system/systemd-logind.service')
assert (r / 'lib/systemd/system/dbus.service').exists()
for path in r.glob('etc/ssh/ssh_host_*'):
    path.unlink()
for path in ('var/lib/dbus/machine-id', 'var/lib/systemd/random-seed', 'etc/machine-id'):
    p = r / path
    if p.exists() or p.is_symlink():
        p.unlink()
(r / 'etc/machine-id').touch()
# Retain downloaded packages and bootstrap records outside the target system.
if (r / 'debootstrap').exists():
    shutil.rmtree(r / 'debootstrap')
for p in (r / 'var/cache/apt/archives').glob('*.deb'):
    p.unlink()
assert not (r / 'opt/kangaroo').exists()
assert not list((r / 'etc/systemd/system').rglob('*kangaroo*'))
subprocess.run(['depmod', '-b', str(r), config['kernel_release']], check=True)
raw = out / 'krotoa-bookworm-4g.ext4'
with raw.open('wb') as f:
    f.truncate(config['rootfs_bytes'])
subprocess.run(['mke2fs', '-q', '-t', 'ext4', '-F', '-b', '4096', '-L', 'KROTOA_ROOT', '-m', '1',
                '-O', '^metadata_csum_seed,^orphan_file', '-E', 'lazy_itable_init=0,lazy_journal_init=0',
                '-d', str(r), str(raw)], check=True)
subprocess.run(['e2fsck', '-f', '-n', str(raw)], check=True)
sparse = out / 'krotoa-bookworm-4g.sparse.img'
subprocess.run(['img2simg', str(raw), str(sparse), '4096'], check=True)
manifest = {
    'status': 'candidate_not_installed_or_hardware_tested',
    'original_seed_recovered': False, 'rootfs_bytes': config['rootfs_bytes'],
    'builder_image': config['builder_image'], 'kernel_provenance': config['kernel_provenance'],
    'charging_gate': 'CW2217 identified; bq25890_charger remains held pending fresh-temperature safety qualification',
    'board_manifest_sha256': sha(board / 'manifest.json'),
    'reboot_policy': 'warm, via systemd-tmpfiles',
    'normal_disk_bootloader_provided': False,
    'operator_public_key_sha256': sha(sshdir / 'authorized_keys'),
    'packages_sha256': sha(w / 'evidence/base-build/packages.tsv'),
    'reference_inputs_sha256': sha(w / 'config/reference_inputs.json'),
    'hardware_inputs_sha256': sha(w / 'config/hardware_inputs.json'),
    'files': {p.name: {'bytes': p.stat().st_size, 'sha256': sha(p)} for p in (raw, sparse)},
}
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
for p in out.iterdir():
    os.chown(p, 1000, 1000)
os.chown(out, 1000, 1000)
print(json.dumps(manifest, indent=2))

#!/usr/bin/env python3
"""Check artifact integrity, FIT extraction and sparse ext4 round-trip locally."""
import datetime
import gzip
import hashlib
import json
from pathlib import Path
import struct
import subprocess

w = Path('/work')
config = json.loads((w / 'config/build.json').read_text())
if not (w / 'artifacts' / config['base_release'] / 'krotoa-bookworm-4g.sparse.img').is_file():
    raise SystemExit('Historical base image was retired. Retained images and hashes are listed in config/retained-backups.json; this validator is for a freshly rebuilt historical candidate.')
record = w / 'evidence/validation' / ('artifacts-' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
record.mkdir(parents=True)

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

checked = []
for directory in ('maintenance', config['base_release'], config['rescue_release'], config['board_release'], config['boot_release']):
    folder = w / 'artifacts' / directory
    manifest = json.loads((folder / 'manifest.json').read_text())
    for name, item in manifest['files'].items():
        file = folder / name
        assert file.stat().st_size == item['bytes'] and sha(file) == item['sha256'], file
        checked.append(str(file.relative_to(w)))

rescue = w / 'artifacts' / config['rescue_release']
dumpimage = w / 'build/uboot-maintenance/tools/dumpimage'
for index, name in enumerate(('kernel.gz', 'fogona.dtb', 'rescue-initramfs.cpio.gz')):
    extracted = w / 'build' / ('validated-' + name)
    subprocess.run([str(dumpimage), '-T', 'flat_dt', '-p', str(index), '-o', str(extracted),
                    str(rescue / 'krotoa-rescue.itb')], check=True, stdout=subprocess.DEVNULL)
    assert sha(extracted) == sha(rescue / name), name
    extracted.unlink()
kernel = gzip.decompress((rescue / 'kernel.gz').read_bytes())
assert kernel[0x38:0x3c] == b'ARM\x64'
assert len(kernel) < 0x8000000
listing = subprocess.check_output(['cpio', '-it'], input=gzip.decompress((rescue / 'rescue-initramfs.cpio.gz').read_bytes())).decode().splitlines()
assert 'init' in listing or './init' in listing
assert not any('ssh_host_' in item for item in listing), 'Rescue must generate its own host key'
assert not any('authorized_keys' in p and 'root/.ssh/' not in p for p in listing)
base = w / 'artifacts' / config['base_release']
sparse = base / 'krotoa-bookworm-4g.sparse.img'
header = sparse.open('rb').read(28)
magic, major, minor, file_header, chunk_header, block_size, blocks, chunks, checksum = struct.unpack('<IHHHHIIII', header)
assert (magic, major, block_size, blocks * block_size) == (0xed26ff3a, 1, 4096, 4294967296)
expanded = w / 'build/validated-rootfs.ext4'
assert not expanded.exists()
try:
    subprocess.run(['simg2img', str(sparse), str(expanded)], check=True)
    assert sha(expanded) == sha(base / 'krotoa-bookworm-4g.ext4')
    subprocess.run(['e2fsck', '-f', '-n', str(expanded)], check=True)
finally:
    expanded.unlink(missing_ok=True)
assert not list((w / 'build/rootfs/etc/ssh').glob('ssh_host_*'))
assert (w / 'build/rootfs/etc/machine-id').stat().st_size == 0
assert not (w / 'build/rootfs/opt/kangaroo').exists()
assert (w / 'build/rootfs/lib/systemd/system/dbus.service').exists()
assert (w / 'build/rootfs/etc/fstab').read_text().startswith('LABEL=KROTOA_ROOT ')
assert 'warm' in (w / 'build/rootfs/etc/tmpfiles.d/krotoa-reboot.conf').read_text()
assert 'Name=usb0' in (w / 'build/rootfs/etc/systemd/network/10-krotoa-usb.link').read_text()
assert 'blacklist bq25890_charger' in (w / 'build/rootfs/etc/modprobe.d/krotoa-bringup.conf').read_text()
for name in ('krotoa-usb.service', 'krotoa-ssh-keys.service', 'ssh.service', 'systemd-logind.service'):
    assert (w / 'build/rootfs/etc/systemd/system/multi-user.target.wants' / name).is_symlink()
result = {'artifact_hashes': 'pass', 'fit_component_extraction': 'pass',
          'sparse_ext4_byte_roundtrip': 'pass', 'ext4_check': 'pass',
          'machine_identity_cleared': 'pass', 'hardware_tested': False,
          'checked_files': checked, 'sparse_chunks': chunks}
(record / 'artifacts.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=2))

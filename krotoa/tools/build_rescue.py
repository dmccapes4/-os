#!/usr/bin/env python3
"""Build a RAM-only rescue FIT from the verified kernel and Debian binaries."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess

w = Path('/work')
base = w / 'build/rootfs'
config = json.loads((w / 'config/build.json').read_text())
if not base.is_dir():
    raise SystemExit('No userspace staging tree. Recreate it with build_base.sh before building a new rescue; retained recovery images are listed in config/retained-backups.json.')
r = w / 'build' / config['rescue_release']
out = w / 'artifacts' / config['rescue_release']
assert Path('/.dockerenv').exists() and os.getuid() == 0
assert (w / 'artifacts' / config['base_release'] / 'manifest.json').exists()
assert not r.exists() and not out.exists(), 'Preserve earlier candidates'
r.mkdir()
out.mkdir(parents=True)
copied = set()

def copy_elf(logical):
    if logical in copied:
        return
    src = base / logical.lstrip('/')
    resolved = src.resolve(strict=True)
    assert resolved.is_relative_to(base), f'Symlink escapes target filesystem: {src}'
    dst = r / logical.lstrip('/')
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(resolved, dst)
    dst.chmod(src.stat().st_mode & 0o777)
    copied.add(logical)
    header = subprocess.check_output(['readelf', '-h', str(src)], text=True)
    assert 'AArch64' in header, logical
    info = subprocess.check_output(['readelf', '-l', '-d', str(src)], text=True)
    for interpreter in re.findall(r'Requesting program interpreter: ([^\]]+)', info):
        copy_elf(interpreter)
    for lib in re.findall(r'\(NEEDED\).*\[([^\]]+)\]', info):
        found = [f'{directory}/{lib}' for directory in ('/lib/aarch64-linux-gnu', '/usr/lib/aarch64-linux-gnu', '/lib')
                 if (base / directory.lstrip('/') / lib).exists()]
        assert found, f'Missing {lib} required by {logical}'
        copy_elf(found[0])

for exe in ('/bin/busybox', '/usr/sbin/sshd', '/usr/bin/ssh-keygen', '/usr/lib/openssh/sftp-server', '/usr/sbin/e2fsck', '/usr/sbin/resize2fs'):
    copy_elf(exe)
release = json.loads((w / 'config/build.json').read_text())['kernel_release']
for name in ('rt9426a_readonly.ko', 'bq25890_charger.ko'):
    logical = f'usr/lib/modules/{release}/updates/kangaroo/{name}'
    dst = r / logical
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(base / logical, dst)
logical = f'usr/lib/modules/{release}/kernel/drivers/i2c/busses/i2c-qcom-geni.ko'
dst = r / logical
dst.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(base / logical, dst)
# Available for explicit inspection/loading after gauge identification; init
# never loads either module automatically.
for directory in ('dev', 'dev/pts', 'proc', 'sys', 'run', 'tmp', 'etc/ssh', 'root/.ssh', 'var/empty', 'var/log', 'usr/local/sbin'):
    (r / directory).mkdir(parents=True, exist_ok=True)
applets = subprocess.check_output(['/usr/bin/qemu-aarch64', str(r / 'bin/busybox'), '--list'], text=True).splitlines()
for applet in applets:
    dst = r / 'bin' / applet
    if not dst.exists():
        dst.symlink_to('busybox')
shutil.copyfile(w / 'rescue/init', r / 'init')
(r / 'init').chmod(0o755)
shutil.copyfile(w / 'rootfs/usr/local/sbin/krotoa-usb', r / 'usr/local/sbin/krotoa-usb')
(r / 'usr/local/sbin/krotoa-usb').chmod(0o755)
key_path = os.environ.get('KROTOA_SSH_PUBKEY_FILE')
if not key_path:
    raise SystemExit('Set KROTOA_SSH_PUBKEY_FILE to the current Krotoa operator public key')
key = Path(key_path)
if not key.is_file():
    raise SystemExit(f'Krotoa operator key not found: {key}')
shutil.copyfile(key, r / 'root/.ssh/authorized_keys')
(r / 'root/.ssh').chmod(0o700)
(r / 'root/.ssh/authorized_keys').chmod(0o600)
(r / 'etc/passwd').write_text('root:x:0:0:root:/root:/bin/sh\nsshd:x:100:65534:sshd:/var/empty:/bin/false\n')
(r / 'etc/group').write_text('root:x:0:\nnogroup:x:65534:\n')
# Non-locked account for UsePAM=no. Its random password is discarded; password
# authentication is disabled, so only the explicit operator key can authenticate.
hashed = subprocess.check_output(['openssl', 'passwd', '-6', '-stdin'], input=secrets.token_hex(32), text=True).strip()
(r / 'etc/shadow').write_text(f'root:{hashed}:20000:0:99999:7:::\nsshd:!:20000:0:99999:7:::\n')
(r / 'etc/shadow').chmod(0o600)
(r / 'etc/nsswitch.conf').write_text('passwd: files\ngroup: files\nshadow: files\nhosts: files\n')
(r / 'etc/hosts').write_text('127.0.0.1 localhost krotoa\n')
(r / 'etc/krotoa-build-id').write_text(config['rescue_release'] + '\nRAM_ONLY_NO_STORAGE_MOUNTS\n')
(r / 'etc/ssh/sshd_config').write_text('''ListenAddress 172.16.43.1
HostKey /etc/ssh/ssh_host_ed25519_key
PermitRootLogin prohibit-password
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitEmptyPasswords no
UsePAM no
AllowUsers root
UseDNS no
PrintMotd no
PidFile /run/sshd.pid
Subsystem sftp /usr/lib/openssh/sftp-server
''')
# Stable ordering, root ownership, and gzip without timestamp. Full binary
# reproducibility is not claimed (account hash and package build vary).
names = subprocess.check_output(['find', '.', '-print0'], cwd=r)
names = b'\0'.join(sorted(names.rstrip(b'\0').split(b'\0'))) + b'\0'
archive = subprocess.check_output(['cpio', '--null', '-o', '--format=newc', '--owner=0:0'], input=names, cwd=r)
(out / 'rescue-initramfs.cpio.gz').write_bytes(gzip.compress(archive, mtime=0))
reference = json.loads((w / 'config/reference_inputs.json').read_text())
for name, dest in (('vmlinuz.gz', 'kernel.gz'),):
    src = w / 'artifacts/reference' / name
    expected = next(f['sha256'] for f in reference['files'] if f['file'].endswith('/' + name))
    assert hashlib.sha256(src.read_bytes()).hexdigest() == expected
    shutil.copyfile(src, out / dest)
board = w / 'artifacts' / config['board_release']
dtb = board / 'sm6225-motorola-fogona-krotoa.dtb'
board_manifest = json.loads((board / 'manifest.json').read_text())
assert hashlib.sha256(dtb.read_bytes()).hexdigest() == board_manifest['files'][dtb.name]['sha256']
shutil.copyfile(dtb, out / 'fogona.dtb')
(out / 'rescue.its').write_text('''/dts-v1/;
/ {
    description = "Krotoa RAM-only rescue; pending hardware validation";
    #address-cells = <1>;
    images {
        kernel {
            description = "Verified fogona kernel";
            data = /incbin/("kernel.gz");
            type = "kernel"; arch = "arm64"; os = "linux"; compression = "gzip";
            hash { algo = "sha256"; };
        };
        fdt {
            description = "Krotoa ChipOne / CW2217 board tree";
            data = /incbin/("fogona.dtb");
            type = "flat_dt"; arch = "arm64"; compression = "none";
            hash { algo = "sha256"; };
        };
        ramdisk {
            description = "RAM rescue; gzip unpacked by Linux";
            data = /incbin/("rescue-initramfs.cpio.gz");
            type = "ramdisk"; arch = "arm64"; os = "linux"; compression = "none";
            hash { algo = "sha256"; };
        };
    };
    configurations {
        default = "rescue";
        rescue { kernel = "kernel"; fdt = "fdt"; ramdisk = "ramdisk"; };
    };
};
''')
subprocess.run([str(w / 'build/uboot-maintenance/tools/mkimage'), '-f', 'rescue.its', 'krotoa-rescue.itb'], cwd=out, check=True)
assert (out / 'krotoa-rescue.itb').stat().st_size < 0x7000000
manifest = {
    'status': 'candidate_not_hardware_tested', 'storage_mounted_at_boot': False,
    'charger_modules_loaded': False,
    'kernel_provenance': 'Verified recovered binary; not a new kernel source build',
    'elf_files': sorted(copied),
    'files': {p.name: {'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
              for p in sorted(out.iterdir()) if p.is_file()},
}
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
for p in out.iterdir():
    os.chown(p, 1000, 1000)
os.chown(out, 1000, 1000)
print(f'Rescue FIT: {(out / "krotoa-rescue.itb").stat().st_size:,} bytes; NOT PHONE TESTED')

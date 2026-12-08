#!/usr/bin/env python3
"""Build the reproducible Krotoa U-Boot wrapper locally, without phone IO."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import uuid

w = Path('/work')
c = json.loads((w / 'config/build.json').read_text())
src = w / 'build/u-boot'
out = w / 'artifacts' / c['boot_release']
build = w / 'build' / ('uboot-' + c['boot_release'])
assert Path('/.dockerenv').exists() and not out.exists() and not build.exists()
pin = '99097812a028c5fd47cf76326b091e0123f603c1'
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=src, text=True).strip() == pin
assert str(uuid.UUID(c['root_partuuid'])) == c['root_partuuid']
envtext = (w / 'config/disk-boot.env.in').read_text().replace('@ROOT_PARTUUID@', c['root_partuuid'])
assert '@ROOT_' not in envtext
linux_args = next(line for line in envtext.splitlines() if line.startswith('linux_args='))
# U-Boot does not recursively expand substitutions inside an expanded value.
# The kernel must receive the literal UUID, not the text ${rootuuid}.
assert '${' not in linux_args
assert 'root=PARTUUID=' + c['root_partuuid'] + ' ' in linux_args
out.mkdir(parents=True)
build.mkdir()
(out / 'krotoa.env').write_text(envtext)
(src / 'board/qualcomm/krotoa-disk.env').write_text(envtext)
board = 'dts/upstream/src/arm64/qcom/sm6225-motorola-fogona.dts'
original = subprocess.check_output(['git', 'show', 'HEAD:' + board], cwd=src, text=True)
(src / board).write_text(original + (w / 'config/uboot-usb.dtsi').read_text())
shutil.copyfile(w / 'artifacts/maintenance/uboot.config', build / '.config')
subprocess.run([str(src / 'scripts/config'), '--file', str(build / '.config'),
                '--set-str', 'ENV_DEFAULT_ENV_TEXT_FILE', 'board/qualcomm/krotoa-disk.env',
                '--set-str', 'LOCALVERSION', '-krotoa', '--disable', 'LOCALVERSION_AUTO'], check=True)
env = dict(os.environ, ARCH='arm64', CROSS_COMPILE='aarch64-linux-gnu-',
           KBUILD_BUILD_USER='krotoa', KBUILD_BUILD_HOST='krotoa-builder',
           KBUILD_BUILD_VERSION='1', SOURCE_DATE_EPOCH='1796601600')
subprocess.run(['make', 'O=' + str(build), 'olddefconfig'], cwd=src, env=env, check=True)
cfg = (build / '.config').read_text()
for line in ('# CONFIG_FASTBOOT_FLASH is not set', 'CONFIG_ENV_IS_NOWHERE=y',
             'CONFIG_CMD_EXT4=y', 'CONFIG_CMD_PART=y', 'CONFIG_CMD_XIMG=y', 'CONFIG_CMD_UNZIP=y'):
    assert line in cfg, line
subprocess.run(['make', 'O=' + str(build), '-j4'], cwd=src, env=env, check=True)
control = (build / 'dts/upstream/src/arm64/qcom/sm6225-motorola-fogona.dtb').read_bytes()
payload = bytearray((build / 'u-boot-nodtb.bin').read_bytes())
assert payload[0x38:0x3c] == b'ARM\x64'
payload[8:16] = bytes(8)
payload.extend(control)
assert b'rootuuid=' + c['root_partuuid'].encode() + b'\0' in payload
assert linux_args.encode() + b'\0' in payload
assert b'kangaroo_boot=' not in payload and b'3b7ac8e9-8787-c05f-3596-31589adc3c06' not in payload
binary = out / 'u-boot-fogona-krotoa.bin'
binary.write_bytes(payload)
(out / 'dummy-ramdisk').write_bytes(bytes(4096))
image = out / 'boot-b-krotoa-bookworm.img'
subprocess.run(['mkbootimg', '--kernel', str(binary), '--ramdisk', str(out / 'dummy-ramdisk'),
                '--header_version', '4', '--base', '0x00000000', '--cmdline', 'krotoa.mode=disk',
                '--output', str(image)], check=True)
b = image.read_bytes()
assert b[:8] == b'ANDROID!' and struct.unpack_from('<I', b, 40)[0] == 4
assert b[4096:4096 + len(payload)] == payload
shutil.copyfile(build / '.config', out / 'uboot.config')
(out / 'control.dtb').write_bytes(control)
manifest = {'status': 'candidate_not_phone_tested', 'target_serial': c['target_serial'],
            'root_partuuid': c['root_partuuid'], 'source_commit': pin,
            'fastboot_flash_compiled_in': False, 'automatic_disk_boot': True,
            'files': {p.name: {'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
                      for p in sorted(out.iterdir()) if p.is_file()}}
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
for p in out.iterdir(): os.chown(p, 1000, 1000)
os.chown(out, 1000, 1000)
print(json.dumps(manifest, indent=2))

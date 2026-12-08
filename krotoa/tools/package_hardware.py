#!/usr/bin/env python3
"""Retain modules, generated source, DT, overlay and provenance before deploy."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess

w = Path(__file__).resolve().parents[1]
out = w / 'artifacts/hardware-20261208-r3'
out.mkdir()
build = w / 'build/krotoa-hardware-modules'
kernel = w / 'build/linux-hardware'
pin = 'c545b9e890d723b5dd0beb6a7a067a0e16088e65'
assert subprocess.check_output(['git', '-C', str(kernel), 'rev-parse', 'HEAD'], text=True).strip() == pin
assert not subprocess.check_output(['git', '-C', str(kernel), 'status', '--porcelain'])
for name in ('cw2217_readonly.ko', 'krotoa_charger.ko', 'read-charger',
             'cw2217_readonly.c', 'bq25890_charger.c', 'charging_policy.h', 'Kbuild'):
    shutil.copy2(build / name, out / name)
for name in ('patch_charger.py', 'test_policy.c', 'read_charger.c'):
    shutil.copy2(w / 'tools/hardware' / name, out / name)
shutil.copy2(w / 'build/kernel-hardware/.config', out / 'kernel.config')
shutil.copytree(w / 'hardware-rootfs', out / 'rootfs')
shutil.copytree(w / 'artifacts/board-20261208-hardware-r2', out / 'board')
shutil.copy2(w / 'artifacts/os-packages-20261208/systemd-timesyncd_252.39-1~deb12u2_arm64.deb', out)
for name in ('prepare_hardware_kernel.sh', 'build_hardware_modules.sh',
             'build_board_hardware.py', 'install_hardware.py', 'package_hardware.py'):
    shutil.copy2(w / 'tools' / name, out / name)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


manifest = {
    'status': 'runtime_tests_passed_pending_persistent_boot',
    'target_serial': 'ZL8324ZNRK',
    'kernel_release': '7.3.0-rc4-kangaroo-fogona+',
    'kernel_source_pin': pin,
    'kernel_source_url': 'https://github.com/W-Floyd/linux',
    'baseline_charger_sha256': sha(kernel / 'drivers/power/supply/bq25890_charger.c'),
    'builder_image': json.loads((w / 'config/build.json').read_text())['builder_image'],
    'kernel_replaced': False,
    'clock': 'standard systemd-timesyncd saved-time floor; RTC direct writes rejected',
    'limits': {'input_ua': 500000, 'charge_ua': 480000, 'regulation_uv': 4208000,
               'temperature_c': [15, 40], 'restart_temperature_c': [17, 38]},
    'files': {str(p.relative_to(out)): {'bytes': p.stat().st_size, 'sha256': sha(p)}
              for p in sorted(out.rglob('*')) if p.is_file()},
}
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(out)

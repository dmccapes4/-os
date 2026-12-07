#!/usr/bin/env python3
"""Package U-Boot maintenance. Local files only; no phone access."""
import hashlib
import json
import pathlib
import struct
import subprocess

root = pathlib.Path('/work')
out = root / 'artifacts/maintenance'
build = root / 'build/uboot-maintenance'
control = (build / 'dts/upstream/src/arm64/qcom/sm6225-motorola-fogona.dtb').read_bytes()
assert control[:4] == bytes.fromhex('d00dfeed')
assert struct.unpack_from('>I', control, 4)[0] == len(control)
payload = bytearray((build / 'u-boot-nodtb.bin').read_bytes())
assert payload[0x38:0x3c] == b'ARM\x64'
original_offset = struct.unpack_from('<Q', payload, 8)[0]
payload[8:16] = bytes(8)  # Motorola ABL's ARM64 placement, same verified packaging format.
payload.extend(control)
for line in (root / 'config/maintenance.env').read_text().splitlines():
    if line.startswith(('bootcmd=', 'fastboot_bootcmd=')):
        assert line.encode() + b'\0' in payload
for foreign in (b'3b7ac8e9-8787-c05f-3596-31589adc3c06', b'ca656aaf-7ddd-7711-dcdd-50735f45bdf1', b'kangaroo_boot='):
    assert foreign not in payload
(out / 'u-boot-fogona-maintenance.bin').write_bytes(payload)
(out / 'control.dtb').write_bytes(control)
(out / 'dummy-ramdisk').write_bytes(bytes(4096))
subprocess.run(['mkbootimg', '--kernel', str(out / 'u-boot-fogona-maintenance.bin'),
                '--ramdisk', str(out / 'dummy-ramdisk'), '--header_version', '4',
                '--base', '0x00000000', '--cmdline', 'krotoa.mode=maintenance',
                '--output', str(out / 'boot-fogona-maintenance.img')], check=True)
boot = (out / 'boot-fogona-maintenance.img').read_bytes()
assert boot[:8] == b'ANDROID!'
assert struct.unpack_from('<I', boot, 20)[0] == 1584
assert struct.unpack_from('<I', boot, 40)[0] == 4
assert struct.unpack_from('<II', boot, 8) == (len(payload), 4096)
assert boot[4096:4096+len(payload)] == payload
manifest = {
    'status': 'packaged_candidate_not_hardware_tested',
    'source_commit': '99097812a028c5fd47cf76326b091e0123f603c1',
    'original_text_offset': original_offset,
    'automatic_disk_boot': False, 'fastboot_flash_compiled_in': False,
    'files': {p.name: {'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
              for p in sorted(out.iterdir()) if p.is_file() and p.name != 'manifest.json'},
}
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps(manifest, indent=2))

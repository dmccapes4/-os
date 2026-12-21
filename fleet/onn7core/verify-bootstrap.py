#!/usr/bin/env python3
"""Check the actual init_boot wire format and embedded maintenance identity."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys


def verify(image_path, public_key_path):
    image = Path(image_path).read_bytes()
    assert len(image) == 8 * 1024 * 1024, 'Expected an 8 MiB init_boot image'
    assert image[:8] == b'ANDROID!', 'Wrong boot image magic'
    kernel_size, ramdisk_size, _, header_size = struct.unpack_from('<4I', image, 8)
    assert kernel_size == 0, 'This image must not replace the kernel'
    assert header_size == 1584, 'Expected a header-v4 image'
    assert struct.unpack_from('<I', image, 40)[0] == 4, 'Wrong header version'
    assert struct.unpack_from('<I', image, 1580)[0] == 0, 'Unexpected boot signature section'
    assert 0 < ramdisk_size <= len(image) - 4096, 'Invalid ramdisk size'
    ramdisk = image[4096:4096 + ramdisk_size]
    assert ramdisk[:4] == b'\x02\x21\x4c\x18', 'Expected legacy LZ4 to match the vendor ramdisk'
    archive = subprocess.run(['lz4', '-d', '-c'], input=ramdisk,
                             stdout=subprocess.PIPE, check=True).stdout
    entries = {}
    pos = 0
    while True:
        assert archive[pos:pos + 6] == b'070701', 'Expected newc archive'
        values = [int(archive[pos + 6 + i * 8:pos + 14 + i * 8], 16) for i in range(13)]
        _, mode, uid, gid, _, _, size, _, _, _, _, namesize, _ = values
        assert uid == gid == 0, 'Unexpected non-root ownership in ramdisk'
        name_start = pos + 110
        name_end = name_start + namesize
        assert archive[name_end - 1] == 0
        name = archive[name_start:name_end - 1].decode()
        pos = (name_end + 3) & ~3
        data = archive[pos:pos + size]
        assert len(data) == size
        pos = (pos + size + 3) & ~3
        if name == 'TRAILER!!!':
            break
        if name.startswith('./'):
            name = name[2:]
        assert not name.startswith('/') and '..' not in Path(name).parts
        assert name not in entries, 'Duplicate archive entry'
        entries[name] = (mode, data)
    assert entries['init'][0] & 0o111, 'Init is not executable'
    assert entries['init'][1].startswith(b'#!/bin/busybox sh\n')
    assert b'/bin/busybox --install -s /bin\n' in entries['init'][1], 'Runtime applet links missing'
    assert b'/sbin/onn-load-module "$file"' in entries['init'][1], 'Dependency loader is not called'
    assert entries['sbin/onn-load-module'][0] & 0o111, 'Dependency loader is not executable'
    assert entries['sbin/onn-load-module'][1].startswith(b'#!/bin/sh\n')
    for name in ['bin/busybox', 'sbin/dropbearmulti', 'sbin/bootloader-reboot']:
        data = entries[name][1]
        assert data[:6] == b'\x7fELF\x02\x01', 'Expected ELF64 little-endian executable'
        assert struct.unpack_from('<H', data, 18)[0] == 183, 'Expected AArch64'
    mode, key = entries['root/.ssh/authorized_keys']
    assert mode & 0o777 == 0o600
    assert key == Path(public_key_path).read_bytes(), 'Maintenance key mismatch'
    assert key.startswith(b'ssh-ed25519 ')
    assert all('PRIVATE KEY' not in name for name in entries)
    print('Verified header-v4 init_boot, ARM64 binaries, root ownership and SSH public key.')
    print('SHA-256:', hashlib.sha256(image).hexdigest())


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: verify-bootstrap.py INIT_BOOT_IMG PUBLIC_KEY')
    verify(*sys.argv[1:])

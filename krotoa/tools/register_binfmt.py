#!/usr/bin/env python3
"""Register only the ARM64 ELF pattern; caller owns removal in its exit trap."""
from pathlib import Path
import struct
import sys

name = sys.argv[1]
assert name in ('krotoa-arm64-build', 'krotoa-arm64-validate')
magic = b'\x7fELF' + bytes((2, 1, 1)) + bytes(9) + struct.pack('<HH', 2, 183)
mask = bytes.fromhex('ffffffffffffff00fffffffffffffffffeffffff')
assert len(magic) == len(mask) == 20
assert magic[18:] == b'\xb7\x00'
native = Path('/usr/bin/qemu-aarch64').read_bytes()[:20]
assert native[18:] == b'>\x00', 'Interpreter must be native x86-64'
assert any((a & m) != (b & m) for a, b, m in zip(native, magic, mask))
escape = lambda value: ''.join(f'\\x{byte:02x}' for byte in value)
entry = f':{name}:M::{escape(magic)}:{escape(mask)}:/usr/bin/qemu-aarch64:FP'
assert not Path('/proc/sys/fs/binfmt_misc', name).exists()
Path('/proc/sys/fs/binfmt_misc/register').write_text(entry)

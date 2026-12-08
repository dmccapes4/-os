#!/usr/bin/env python3
"""Reject any ELF that would put bytes outside RP2040 SRAM."""
import hashlib
import json
from pathlib import Path
import struct

w = Path('/work')
elf = w / 'artifacts/nrf24_wiring_check.elf'
data = elf.read_bytes()
assert data[:6] == b'\x7fELF\x01\x01', 'Must be little-endian ELF32'
assert struct.unpack_from('<H', data, 18)[0] == 40, 'Must be ARM'
entry, phoff = struct.unpack_from('<II', data, 24)
phentsize, phnum = struct.unpack_from('<HH', data, 42)
segments = []
for i in range(phnum):
    kind, offset, vaddr, paddr, filesz, memsz, flags, align = struct.unpack_from('<8I', data, phoff+i*phentsize)
    if kind != 1:
        continue
    assert 0x20000000 <= paddr <= paddr+memsz <= 0x20042000, hex(paddr)
    assert 0x20000000 <= vaddr <= vaddr+memsz <= 0x20042000, hex(vaddr)
    assert filesz <= memsz and offset+filesz <= len(data)
    segments.append({'address': hex(paddr), 'file_bytes': filesz, 'memory_bytes': memsz})
assert segments and 0x20000000 <= (entry & ~1) < 0x20042000
manifest = {
    'status': 'built_not_tested_on_device', 'target': 'RP2040 Pico',
    'load_region': 'SRAM only; no flash segments', 'segments': segments,
    'entry': hex(entry), 'pins': {'CE': 20, 'CSN': 17, 'SCK': 18, 'MOSI': 19, 'MISO': 16},
    'limitations': ['Does not independently prove CE continuity', 'Does not prove over-air link'],
    'files': {p.name: {'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
              for p in (elf, w / 'artifacts/picotool-arm64')},
}
(w / 'artifacts/manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
print(json.dumps(manifest, indent=2))

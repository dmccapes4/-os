#!/usr/bin/env python3
"""Validate fresh Krotoa GPT captures and bind the C helper to exact preimages.

Input directory: primary.bin = LUN sectors 0..5; backup.bin = last 5 sectors.
Never accesses a phone. Generated header is specific to this capture and cannot
be used after firmware changes slot flags without a fresh review and build.
"""
import hashlib
import json
from pathlib import Path
import struct
import sys
import uuid
import zlib

if not __debug__:
    raise SystemExit("Refusing optimized Python: handset identity assertions must remain enabled")

S = 4096
directory = Path(sys.argv[1]).resolve()
prefix = (directory / "primary.bin").read_bytes()
suffix = (directory / "backup.bin").read_bytes()
assert len(prefix) == 6 * S and len(suffix) == 5 * S
sectors = [prefix[S:2*S], prefix[2*S:3*S], suffix[:S], suffix[4*S:5*S]]

for idx, here, other, table_lba, table_idx in [(0, 1, 241663, 2, 1), (3, 241663, 1, 241659, 2)]:
    h = bytearray(sectors[idx])
    assert h[:8] == b"EFI PART"
    assert struct.unpack_from("<II", h, 8) == (65536, 92)
    assert struct.unpack_from("<QQ", h, 24) == (here, other)
    assert struct.unpack_from("<QII", h, 72) == (table_lba, 25, 128)
    assert str(uuid.UUID(bytes_le=bytes(h[56:72]))) == "82813d66-609a-40aa-8ada-1c340feb73a2"
    saved = struct.unpack_from("<I", h, 16)[0]
    struct.pack_into("<I", h, 16, 0)
    assert zlib.crc32(h[:92]) == saved
    assert zlib.crc32(sectors[table_idx][:3200]) == struct.unpack_from("<I", h, 88)[0]
assert sectors[1][:3200] == sectors[2][:3200]
e = sectors[1][15*128:16*128]
assert str(uuid.UUID(bytes_le=e[16:32])) == "4e175751-08ef-3b45-e032-b418170390e3"
assert struct.unpack_from("<QQ", e, 32) == (65332, 89907)
assert e[56:].decode("utf-16-le").rstrip("\0") == "boot_b"
attributes = struct.unpack_from("<Q", e, 48)[0]
assert attributes & (1 << 50), "boot_b is not active"
assert not attributes & (1 << 55), "boot_b is unbootable"
header = "/* Generated from validated Krotoa metadata; do not hand edit. */\n"
header += f"#define REVIEWED_OLD_ATTRIBUTES UINT64_C(0x{attributes:016x})\n"
header += "static const unsigned char reviewed_preimage[4][4096] = {\n"
for sector in sectors:
    header += "{\n"
    for i in range(0, S, 32):
        header += ",".join(f"0x{x:02x}" for x in sector[i:i+32]) + ",\n"
    header += "},\n"
header += "};\n"
(directory / "reviewed_identity.h").write_text(header)
report = {"target_serial": "ZL8324ZNRK", "old_attributes": f"0x{attributes:016x}",
          "new_attributes": f"0x{attributes | (1 << 54):016x}",
          "permitted_change": "boot_b GPT success bit 54 and dependent GPT CRCs only",
          "primary_sha256": hashlib.sha256(prefix).hexdigest(),
          "backup_sha256": hashlib.sha256(suffix).hexdigest(),
          "header_sha256": hashlib.sha256(header.encode()).hexdigest()}
(directory / "identity.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))

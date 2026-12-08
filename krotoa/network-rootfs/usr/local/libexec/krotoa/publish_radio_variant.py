#!/usr/bin/python3
"""Publish this handset's recorded radio variant before starting its modem.

Format/ordering reference: W-Floyd/pmaports commit
3893b684538f28fa85656dda38a412f4b31fb774, fogona-mmi-radio.py.
Reads the hardware partition only; writes the kernel's volatile SMEM attribute.
"""
from pathlib import Path
import os
import struct


def radio_variant(blob: bytes) -> str:
    tags = {}
    offset = 0
    while offset + 44 <= len(blob):
        raw_name = blob[offset:offset + 32].split(b'\0', 1)[0]
        if not raw_name:
            break
        if not all(32 <= value < 127 for value in raw_name):
            raise ValueError('Invalid hardware record name')
        size = struct.unpack_from('>I', blob, offset + 32)[0]
        end = offset + 44 + size
        if size > 4096 or end > len(blob):
            raise ValueError('Truncated or oversized hardware record')
        name = raw_name.decode('ascii')
        if name in ('radio', 'radio/.range'):
            if name in tags:
                raise ValueError('Duplicate radio hardware record')
            payload = blob[offset + 44:end]
            if not payload.endswith(b'\0'):
                raise ValueError('Unterminated radio hardware record')
            tags[name] = payload[:-1].decode('ascii')
        offset += 44 + ((size + 3) & ~3)
    radio = tags.get('radio')
    allowed = tags.get('radio/.range', '').split(',')
    if radio not in ('ATT', 'RET') or radio not in allowed:
        raise ValueError('Missing or unsupported radio variant; refusing to guess')
    return radio


def main() -> None:
    if os.geteuid() != 0:
        raise SystemExit('Root is required to publish the hardware variant')
    serial = Path('/sys/firmware/devicetree/base/serial-number').read_bytes().rstrip(b'\0')
    if serial != b'ZL8324ZNRK':
        raise SystemExit('This configuration is for Krotoa only')
    modems = [p for p in Path('/sys/class/remoteproc').glob('remoteproc*')
              if (p / 'name').read_text().strip() == 'modem']
    if len(modems) != 1 or (modems[0] / 'state').read_text().strip() != 'offline':
        raise SystemExit('Publish the radio variant only while the modem is offline')
    attr = Path('/sys/bus/platform/devices/mmi-unit-info/radio')
    if not attr.is_file():
        raise SystemExit('The kernel Motorola unit-info driver is unavailable')
    with open('/dev/disk/by-partlabel/hw', 'rb') as source:
        radio = radio_variant(source.read(1 << 20))
    attr.write_text(radio)
    if attr.read_text().strip() != radio:
        raise SystemExit('Radio variant readback failed')
    print(f'Published hardware radio variant {radio} before modem startup', flush=True)


if __name__ == '__main__':
    main()

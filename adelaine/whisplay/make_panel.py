#!/usr/bin/env python3
"""Generate Linux MIPI DBI v1 init firmware for a Whisplay ST7789 panel.

Register values follow PiSugar/Whisplay runtime/whisplay.py _init_display
(Apache-2.0). Firmware encoding follows Linux panel-mipi-dbi.c.
This program only generates an artifact; it does not install or enable it.
"""
import argparse
from pathlib import Path

# (MIPI command, parameters). NOP with one parameter encodes a delay in ms.
COMMANDS = (
    (0x11, ()), (0x00, (120,)),
    (0x36, (0xC0,)), (0x3A, (0x05,)),
    (0xB2, (0x0C, 0x0C, 0x00, 0x33, 0x33)),
    (0xB7, (0x35,)), (0xBB, (0x32,)), (0xC2, (0x01,)),
    (0xC3, (0x15,)), (0xC4, (0x20,)), (0xC6, (0x0F,)),
    (0xD0, (0xA4, 0xA1)),
    (0xE0, (0xD0, 0x08, 0x0E, 0x09, 0x09, 0x05, 0x31,
            0x33, 0x48, 0x17, 0x14, 0x15, 0x31, 0x34)),
    (0xE1, (0xD0, 0x08, 0x0E, 0x09, 0x09, 0x15, 0x31,
            0x33, 0x48, 0x17, 0x14, 0x15, 0x31, 0x34)),
    (0x21, ()), (0x29, ()),
)


def firmware():
    data = bytearray(b'MIPI DBI' + bytes(7) + b'\x01')
    for command, parameters in COMMANDS:
        data.extend((command, len(parameters), *parameters))
    return bytes(data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    with args.output.open('xb') as output:
        output.write(firmware())
    print(f'Wrote {len(firmware())} bytes to {args.output}; not installed')

#!/usr/bin/env python3
"""Capture only this diagnostic's USB serial device, then return it to BOOTSEL."""
import array
import fcntl
import os
from pathlib import Path
import select
import sys
import termios
import time

deadline = time.monotonic() + 25
ports = []
fd = None
while time.monotonic() < deadline:
    ports = []
    for port in Path('/sys/class/tty').glob('ttyACM*'):
        for parent in (port / 'device').resolve().parents:
            try:
                if ((parent / 'idVendor').read_text().strip() == '2e8a' and
                    (parent / 'idProduct').read_text().strip() == '000a' and
                    # The SDK's default string buffer truncates this product
                    # to 19 characters with its default buffer. Accept that exact identity
                    # as well as the full string; never match arbitrary CDC.
                    (parent / 'product').read_text().strip() in
                    ('Herrij_nRF24_RAM_check', 'Herrij_nRF24_RAM_ch')):
                    ports.append('/dev/' + port.name)
                    break
            except FileNotFoundError:
                continue
    if len(ports) > 1:
        raise SystemExit(f'Expected one diagnostic serial port; found {ports}')
    if len(ports) == 1:
        try:
            fd = os.open(ports[0], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
            break
        except (FileNotFoundError, PermissionError):
            # sysfs enumeration can precede creation/udev permissions of the
            # device node. Retry the same identity rather than requiring root.
            pass
    time.sleep(0.2)
if fd is None:
    raise SystemExit(f'No accessible diagnostic serial port; found {ports}')
attrs = termios.tcgetattr(fd)
attrs[0] = 0
attrs[1] = 0
attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
attrs[3] = 0
attrs[4] = attrs[5] = termios.B115200
attrs[6][termios.VMIN] = 0
attrs[6][termios.VTIME] = 0
termios.tcsetattr(fd, termios.TCSANOW, attrs)
fcntl.ioctl(fd, termios.TIOCMBIS, array.array('i', [termios.TIOCM_DTR]))
transcript = bytearray()
sent_return = False
deadline = time.monotonic() + 25
try:
    while time.monotonic() < deadline:
        ready, _, _ = select.select([fd], [], [], 0.5)
        if ready:
            try:
                chunk = os.read(fd, 8192)
            except OSError:
                if sent_return:
                    break
                raise
            if not chunk:
                if sent_return:
                    break
                continue
            transcript.extend(chunk)
            sys.stdout.write(chunk.decode(errors='replace'))
            sys.stdout.flush()
        if (not sent_return and b'NRF24_CHECK RAM_ONLY' in transcript and
                b'RESULT ' in transcript and transcript.count(b'ALIVE ') >= 2):
            os.write(fd, b'b')
            sent_return = True
        if b'RETURNING_TO_BOOTSEL' in transcript:
            break
finally:
    os.close(fd)
if b'RESULT ' not in transcript:
    raise SystemExit('No conclusive radio result captured')
if not sent_return:
    raise SystemExit('Diagnostic did not reach the return-to-BOOTSEL step')

#!/usr/bin/env python3
"""Request Fastboot through MediaTek's normal READY/FASTBOOT serial interface.

This only sends the documented boot-mode token to VID 0e8d/PID 2000.
Authentication challenges are terminal failures, not a fallback path.
"""
import argparse
import fcntl
import os
from pathlib import Path
import select
import struct
import termios
import time
import tty


class AuthenticationRequired(PermissionError):
    pass


def preloader_ports(usb_port):
    for entry in Path('/sys/class/tty').glob('ttyACM*'):
        device = (entry / 'device').resolve()
        for parent in [device, *device.parents]:
            try:
                vid = (parent / 'idVendor').read_text().strip()
                pid = (parent / 'idProduct').read_text().strip()
                number = (parent / 'devnum').read_text().strip()
            except (FileNotFoundError, PermissionError):
                continue
            if vid == '0e8d' and pid == '2000' and parent.name == usb_port:
                yield Path('/dev') / entry.name, (parent.name, number)
            break


def request(port, timeout=2.2):
    access_deadline = time.monotonic() + 0.5
    while True:
        try:
            fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
            break
        except PermissionError:
            if time.monotonic() >= access_deadline:
                raise
            time.sleep(0.01)
    try:
        tty.setraw(fd, termios.TCSANOW)
        settings = termios.tcgetattr(fd)
        settings[2] |= termios.CLOCAL | termios.CREAD
        settings[4] = settings[5] = termios.B115200
        termios.tcsetattr(fd, termios.TCSANOW, settings)
        try:
            fcntl.ioctl(fd, termios.TIOCMBIS,
                        struct.pack('I', termios.TIOCM_DTR | termios.TIOCM_RTS))
        except OSError:
            pass
        deadline = time.monotonic() + timeout
        data = b''
        sent = False
        while time.monotonic() < deadline:
            readable, _, _ = select.select([fd], [], [], 0.05)
            if not readable:
                continue
            chunk = os.read(fd, 256)
            if not chunk:
                break
            data = (data + chunk)[-1024:]
            if any(token in data for token in (b'METASLA', b'METAFORB', b'FORBIDDEN')):
                raise AuthenticationRequired('Preloader requires authenticated service access; stopped.')
            if not sent and b'READY' in data:
                print('Preloader READY received; requesting Fastboot.', flush=True)
                if os.write(fd, b'FASTBOOT') != 8:
                    raise OSError('Incomplete boot-mode token write')
                sent = True
            if sent and b'TOOBTSAF' in data:
                print('Fastboot request acknowledged.', flush=True)
                return True
        print('No Fastboot acknowledgement:', repr(data), flush=True)
        return False
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--usb-port', default='1-2.1.2', help='Physical USB path for this tablet')
    parser.add_argument('--timeout', type=float, default=180)
    args = parser.parse_args()
    seen = set()
    deadline = time.monotonic() + args.timeout
    print('Waiting for the tablet preloader on USB port', args.usb_port, flush=True)
    while time.monotonic() < deadline:
        for port, identity in preloader_ports(args.usb_port):
            if identity in seen:
                continue
            seen.add(identity)
            print('Preloader serial interface:', port, flush=True)
            try:
                if request(port):
                    return 0
            except AuthenticationRequired:
                raise
            except OSError as exc:
                print('Serial interface closed:', exc, flush=True)
        time.sleep(0.02)
    print('No supported Fastboot transition completed.', flush=True)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())

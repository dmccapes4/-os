"""Read the GPi Case's standard Linux input events without Python evdev."""

from collections import namedtuple
import fcntl
import os
from pathlib import Path
import struct


EV_KEY = 1
EV_ABS = 3
ABS_HAT0X = 16
ABS_HAT0Y = 17
BTN_SOUTH = 304
BTN_EAST = 305
BTN_NORTH = 307
BTN_WEST = 308
BTN_TL = 310
BTN_TR = 311
BTN_SELECT = 314
BTN_START = 315
EVIOCGRAB = 0x40044590
INPUT_EVENT = struct.Struct('@llHHi')
Event = namedtuple('Event', 'type code value')


class Gamepad:
    def __init__(self, path, grab=False):
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            if grab:
                fcntl.ioctl(self.fd, EVIOCGRAB, 1)
        except OSError:
            os.close(self.fd)
            raise

    def read(self):
        data = os.read(self.fd, INPUT_EVENT.size * 32)
        if not data:
            raise OSError('Gamepad disconnected')
        return (Event(kind, code, value) for _, _, kind, code, value in INPUT_EVENT.iter_unpack(data))

    def close(self):
        os.close(self.fd)


def find_gamepad(grab=False):
    for event in Path('/sys/class/input').glob('event*'):
        device = event / 'device'
        try:
            name = (device / 'name').read_text().lower()
            vendor = (device / 'id/vendor').read_text().strip()
            product = (device / 'id/product').read_text().strip()
            if 'x-box' in name or 'xbox' in name or (vendor, product) == ('045e', '028e'):
                return Gamepad(f'/dev/input/{event.name}', grab=grab)
        except OSError:
            continue
    return None

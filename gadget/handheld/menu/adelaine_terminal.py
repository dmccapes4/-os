#!/usr/bin/env python3
"""Adelaine's menu for Gadget's gamepad-driven console."""

from array import array
import fcntl
import mmap
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import termios
import tty

from PIL import Image, ImageDraw

from adelaine_link import Adelaine, photo_order


INTERVAL_PRESETS = (1, 5, 10, 30, 60, 120, 300, 600, 3600)
ROWS = (
    ('capture', 'Take a photo on Adelaine and display it'),
    ('set-interval', 'Change the capture interval in seconds'),
    ('browse-media', 'Select a saved photo to display'),
    ('download', 'Copy the archive to Gadget'),
    ('latest', 'Display the latest saved photo'),
    ('ble-status', 'Find Adelaine over Bluetooth'),
)
ERRORS = (OSError, ValueError, RuntimeError, subprocess.SubprocessError)


def dialog(*args):
    result = subprocess.run(
        ['dialog', '--stdout', '--no-mouse', '--no-shadow', '--title', 'Adelaine',
         '--ok-label', 'START', '--cancel-label', 'Back', *args],
        stdout=subprocess.PIPE, text=True, check=False,
    )
    return result.stdout if result.returncode == 0 else None


def menu(prompt, rows, selected=None):
    columns, lines = shutil.get_terminal_size((80, 28))
    height = max(10, min(23, lines - 1))
    width = max(35, min(76, columns - 2))
    visible = max(3, height - 8)
    default = ('--default-item', selected) if selected is not None else ()
    entries = [field for row in rows for field in row]
    return dialog(*default, '--menu', prompt, str(height), str(width), str(visible), *entries)


def message(text):
    dialog('--msgbox', text[:850], '10', '65')


def notify(text):
    dialog('--infobox', text, '5', '60')


def text_label(name):
    return ''.join(character if character.isprintable() else '?' for character in name)


def local_console():
    try:
        active = Path('/sys/class/tty/tty0/active').read_text().strip()
        local_tty = f'/dev/{active}'
        if os.ttyname(sys.stdin.fileno()) == local_tty:
            return active
        if os.environ.get('TMUX'):
            clients = subprocess.check_output(
                ['tmux', 'list-clients', '-F', '#{client_tty}'],
                text=True, stderr=subprocess.DEVNULL, timeout=2,
            ).splitlines()
            if clients == [local_tty]:
                return active
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def framebuffer_geometry(fd):
    mode = bytearray(160)
    fcntl.ioctl(fd, 0x4600, mode)  # FBIOGET_VSCREENINFO
    width, height, virt_width, virt_height, x, y, bits, gray, *fields = struct.unpack_from('=17I', mode)
    stride = int(Path('/sys/class/graphics/fb0/stride').read_text())
    if (bits != 16 or gray or fields != [11, 5, 0, 5, 6, 0, 0, 5, 0]
            or min(width, height) < 40 or x + width > virt_width or y + height > virt_height
            or stride < 2 * virt_width):
        raise ValueError('Unsupported framebuffer layout')
    return width, height, virt_height, x, y, stride


def image_frame(photo, name, width, height):
    image = photo.copy()
    image.thumbnail((width, height - 24), Image.Resampling.LANCZOS)
    frame = Image.new('RGB', (width, height))
    frame.paste(image, ((width - image.width) // 2, (height - 24 - image.height) // 2))
    ImageDraw.Draw(frame).text((7, height - 19), f'{text_label(name)[-45:]}   START or SELECT: back',
                              fill='white')
    rgb = frame.tobytes()
    pixels = array('H', (((red & 248) << 8) | ((green & 252) << 3) | (blue >> 3)
                         for red, green, blue in zip(rgb[0::3], rgb[1::3], rgb[2::3])))
    return pixels.tobytes()


def show_on_framebuffer(photo, name, active):
    with open('/dev/fb0', 'r+b', buffering=0) as device:
        width, height, virt_height, x, y, stride = framebuffer_geometry(device.fileno())
        pixels = image_frame(photo, name, width, height)
        offsets = [(y + row) * stride + x * 2 for row in range(height)]
        line = width * 2
        with mmap.mmap(device.fileno(), stride * virt_height) as screen:
            backup = [screen[offset:offset + line] for offset in offsets]
            try:
                for row, offset in enumerate(offsets):
                    screen[offset:offset + line] = pixels[row * line:(row + 1) * line]
                os.read(sys.stdin.fileno(), 1)
            finally:
                if Path('/sys/class/tty/tty0/active').read_text().strip() == active:
                    for offset, original in zip(offsets, backup):
                        screen[offset:offset + line] = original


def show_in_terminal(photo, name):
    columns, lines = shutil.get_terminal_size((80, 28))
    image = photo.copy()
    image.thumbnail((max(1, columns - 1), max(2, (lines - 3) * 4)), Image.Resampling.LANCZOS)
    width, height = image.size
    image = image.resize((width, max(2, (height + 1) // 2)), Image.Resampling.LANCZOS)
    pixels = image.load()
    rows = []
    for y in range(0, image.height, 2):
        row = []
        for x in range(image.width):
            red, green, blue = pixels[x, y]
            below = pixels[x, y + 1] if y + 1 < image.height else (0, 0, 0)
            row.append(f'\x1b[38;2;{red};{green};{blue}m\x1b[48;2;{below[0]};{below[1]};{below[2]}m▀')
        rows.append(''.join(row) + '\x1b[0m')
    print('\n'.join(rows), flush=True)
    print(f'{text_label(name)[-45:]} · START or SELECT: back', flush=True)
    os.read(sys.stdin.fileno(), 1)


def show_photo(path):
    with Image.open(path) as source:
        photo = source.convert('RGB')
    fd = sys.stdin.fileno()
    settings = termios.tcgetattr(fd)
    print('\x1b[?1049h\x1b[?25l\x1b[2J\x1b[H', end='', flush=True)
    try:
        tty.setcbreak(fd)
        active = local_console()
        if active:
            try:
                show_on_framebuffer(photo, path.name, active)
                return
            except (OSError, ValueError):
                pass
        show_in_terminal(photo, path.name)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, settings)
        print('\x1b[0m\x1b[?25h\x1b[?1049l', end='', flush=True)


def browse(client):
    names = client.local_photos()
    try:
        names.update(client.photos())
    except ERRORS:
        if not names:
            raise
    names = sorted(names, key=photo_order, reverse=True)
    if not names:
        message('No photos are available.')
        return
    rows = [(str(i), text_label(name).removeprefix('onn/Photo/')) for i, name in enumerate(names)]
    selected = None
    while True:
        selected = menu('Select a saved photo', rows, selected)
        if selected is None:
            return
        try:
            show_photo(client.fetch(names[int(selected)]))
        except ERRORS as exc:
            message(str(exc))


def set_interval(client):
    current = client.interval()
    presets = sorted({*INTERVAL_PRESETS, current})
    rows = [(str(seconds), f'{seconds} seconds' + (' (current)' if seconds == current else ''))
            for seconds in presets]
    choice = menu('Capture interval', [*rows, ('custom', 'Enter 1–3600 seconds')], str(current))
    if choice == 'custom':
        choice = dialog('--inputbox', 'Enter the interval in seconds', '9', '50', str(current))
    if choice is not None:
        if not re.fullmatch(r'[0-9]{1,4}', choice) or not 1 <= int(choice) <= 3600:
            raise ValueError('Enter 1–3600 seconds')
        message(f'Capture interval set to {client.set_interval(int(choice))} seconds.')


def main():
    client = Adelaine()
    selected = None
    while True:
        selected = menu('D-pad: select   START: open   SELECT: back', ROWS, selected)
        if selected is None:
            return 0
        try:
            if selected == 'capture':
                notify('Capturing on Adelaine…')
                _, path = client.capture()
                show_photo(path)
            elif selected == 'set-interval':
                set_interval(client)
            elif selected == 'browse-media':
                browse(client)
            elif selected == 'download':
                notify('Downloading media from Adelaine…')
                count = client.download()
                message(f'Copied {count} media files to {client.store}')
            elif selected == 'latest':
                notify('Loading the latest photo…')
                _, path = client.latest()
                show_photo(path)
            elif selected == 'ble-status':
                notify('Finding Adelaine over Bluetooth…')
                message(client.find_over_ble())
        except ERRORS as exc:
            message(str(exc) or 'Adelaine operation failed')


if __name__ == '__main__':
    sys.exit(main())

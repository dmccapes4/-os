"""Adelaine's SSH controls and Gadget's on-demand photo cache."""

import json
import os
from ipaddress import IPv4Address
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import struct
import subprocess
import tarfile
import tempfile


REMOTE_STORE = PurePosixPath('/var/lib/adelaine/images')
LATEST_ID = '/var/lib/adelaine/latest_id'
HOME_ADDRESS = '10.0.0.241'
USB_ADDRESS = '192.168.73.2'
ADDRESS_FILE = Path.home() / '.config/gpi/adelaine-host'
MAKE = ('make', '--no-print-directory', '-s', '-C', '/adelaine')
DEVICE = '/usr/local/sbin/adelaine-device'
JPEG_SUFFIXES = {'.jpg', '.jpeg'}
MEDIA_SUFFIXES = JPEG_SUFFIXES | {'.png', '.avi', '.mp4', '.mov', '.mkv', '.webm'}
PREVIEW_WIDTH, PREVIEW_HEIGHT = 320, 180

PREVIEW = '''
set -eu
restore=
if systemctl is-active --quiet adelaine-camera.path; then
    restore=adelaine-camera.path
elif systemctl is-active --quiet adelaine-camera.service; then
    restore=adelaine-camera.service
fi
trap 'if [ -n "$restore" ]; then systemctl start "$restore"; fi' EXIT
trap 'exit 130' INT
trap 'exit 129' HUP
trap 'exit 143' TERM
systemctl stop adelaine-camera.path adelaine-camera.service
/usr/local/sbin/adelaine-camera-worker --preview "$1" "$2"
'''


def photo_path(name):
    path = PurePosixPath(name)
    if (path.is_absolute() or '..' in path.parts or path.as_posix() != name
            or path.suffix.lower() not in JPEG_SUFFIXES):
        raise ValueError('Invalid Adelaine photo path')
    return path


def photo_order(name):
    path = photo_path(name)
    numbered = len(path.parts) == 1 and re.fullmatch(r'[0-9]{1,20}', path.stem)
    return bool(numbered), int(path.stem) if numbered else 0, name


def preview_ppm(raw):
    header = f'P6\n{PREVIEW_WIDTH} {PREVIEW_HEIGHT}\n255\n'.encode()
    pixels = bytearray(len(raw) // 2 * 3)
    for offset, (pixel,) in enumerate(struct.iter_unpack('<H', raw)):
        red, green, blue = (pixel >> 11), (pixel >> 5) & 63, pixel & 31
        index = offset * 3
        pixels[index] = (red << 3) | (red >> 2)
        pixels[index + 1] = (green << 2) | (green >> 4)
        pixels[index + 2] = (blue << 3) | (blue >> 2)
    return header + pixels


class Adelaine:
    def __init__(self, store=None):
        self.store = Path(store or os.environ.get('ADELAINE_IMAGE_DIR', Path.home() / 'adelaine-images'))

    def ssh_args(self):
        saved = ADDRESS_FILE.read_text().strip() if ADDRESS_FILE.is_file() else ''
        address = os.environ.get('ADELAINE_HOST') or saved or HOME_ADDRESS
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]*', address):
            raise ValueError('ADELAINE_HOST must be a hostname or IPv4 address')
        host_key_alias = os.environ.get('ADELAINE_HOST_KEY_ALIAS', HOME_ADDRESS)
        keys = [Path.home() / '.ssh' / name for name in ('id_adelaine_menu', 'id_adelaine', 'id_ed25519')]
        key = next((path for path in keys if path.is_file()), keys[-1])
        args = ['ssh', '-nT', '-i', os.environ.get('ADELAINE_KEY', str(key)),
                '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
                '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=5',
                '-o', 'IPQoS=none', '-o', 'ServerAliveInterval=6', '-o', 'ServerAliveCountMax=3']
        try:
            route = subprocess.check_output(['ip', '-4', 'route', 'get', '192.168.73.2'],
                                            text=True, stderr=subprocess.DEVNULL, timeout=2)
        except (OSError, subprocess.SubprocessError):
            route = ''
        if 'linkdown' not in route and re.search(r'\bsrc 192\.168\.73\.1\b', route):
            args += ['-b', '192.168.73.1', '-p', '2222']
            address = USB_ADDRESS
            host_key_alias = os.environ.get('ADELAINE_USB_HOST_KEY_ALIAS', host_key_alias)
        return [*args, '-o', f'HostKeyAlias={host_key_alias}', f'root@{address}']

    def find_over_ble(self):
        from adelaine_le import Bluetooth, connected_status

        address = os.environ.get('ADELAINE_BLE_ADDRESS', 'B8:27:EB:0B:38:78')
        status = connected_status(address)
        if status is None:
            with Bluetooth(address) as peer:
                status = peer.command('status', 'ok status ', timeout=8)
        match = re.search(r'\bip=([^\s]+)', status)
        wifi = []
        for candidate in match[1].split(',') if match else []:
            try:
                ip = IPv4Address(candidate)
            except ValueError:
                continue
            if str(ip) != USB_ADDRESS and not ip.is_loopback and not ip.is_unspecified:
                wifi.append(str(ip))
        if not wifi:
            return f'{status}\nAdelaine reported no Wi-Fi address.'

        ADDRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
        ADDRESS_FILE.write_text(wifi[0] + '\n')
        return f'{status}\nSaved Wi-Fi address {wifi[0]} for SSH. Use Refresh to reconnect.'

    def remote(self, *args, timeout=45):
        result = subprocess.run([*self.ssh_args(), shlex.join(args)],
                                capture_output=True, timeout=timeout, check=False)
        if result.returncode:
            detail = (result.stderr or result.stdout).decode(errors='replace').strip()
            raise RuntimeError(detail or f'Adelaine command exited {result.returncode}')
        return result.stdout

    def local_photos(self):
        return {path.relative_to(self.store).as_posix() for path in self.store.rglob('*')
                if path.is_file() and path.suffix.lower() in JPEG_SUFFIXES}

    def photos(self):
        names = self.remote('find', str(REMOTE_STORE), '-type', 'f', '(', '-iname', '*.jpg',
                            '-o', '-iname', '*.jpeg', ')', '-printf', r'%P\0')
        return {photo_path(os.fsdecode(name)).as_posix() for name in names.split(b'\0') if name}

    def fetch(self, name, refresh=False):
        relative = photo_path(name)
        destination = self.store.joinpath(*relative.parts)
        if destination.is_file() and not refresh:
            return destination
        data = self.remote('cat', str(REMOTE_STORE / relative))
        if not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9'):
            raise RuntimeError(f'Adelaine did not return a complete JPEG for {name}')
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(data)
                stream.close()
                temporary.replace(destination)
            finally:
                temporary.unlink(missing_ok=True)
        return destination

    def capture(self):
        result = self.remote(*MAKE, 'capture', timeout=70).decode(errors='replace')
        match = re.search(r'^/var/lib/adelaine/images/([0-9]+\.jpg)$', result, re.MULTILINE)
        if not match:
            raise RuntimeError('Capture returned no saved photo path')
        return match[1], self.fetch(match[1], refresh=True)

    def latest_name(self):
        image_id = self.remote('cat', LATEST_ID).strip()
        if not re.fullmatch(rb'[1-9][0-9]*', image_id):
            raise RuntimeError('Adelaine did not report a latest photo')
        return image_id.decode('ascii') + '.jpg'

    def latest(self):
        name = self.latest_name()
        return name, self.fetch(name, refresh=True)

    def interval(self):
        response = self.remote(DEVICE, 'device-status').decode('utf-8').strip()
        if not response.startswith('ok '):
            raise RuntimeError(response or 'Adelaine did not report a capture interval')
        seconds = json.loads(response[3:]).get('interval_seconds')
        if type(seconds) is not int or not 1 <= seconds <= 3600:
            raise RuntimeError('Adelaine reported an invalid capture interval')
        return seconds

    def set_interval(self, seconds):
        if type(seconds) is not int or not 1 <= seconds <= 3600:
            raise ValueError('Capture interval must be 1–3600 seconds')
        self.remote(*MAKE, 'interval', f'INTERVAL={seconds}', timeout=70)
        return self.interval()

    def download(self):
        """Copy a single archive stream, publishing each complete file atomically."""
        self.store.mkdir(parents=True, exist_ok=True)
        root = self.store.resolve()
        command = shlex.join(('tar', '-C', str(REMOTE_STORE), '-cf', '-', '.'))
        count = 0
        with tempfile.TemporaryFile() as errors, subprocess.Popen(
                [*self.ssh_args(), command], stdout=subprocess.PIPE, stderr=errors) as process:
            try:
                with tarfile.open(fileobj=process.stdout, mode='r|') as archive:
                    for entry in archive:
                        path = PurePosixPath(entry.name)
                        if not entry.isfile() or path.suffix.lower() not in MEDIA_SUFFIXES:
                            continue
                        if path.is_absolute() or '..' in path.parts:
                            raise RuntimeError('Adelaine returned an invalid archive path')
                        destination = root.joinpath(*path.parts)
                        if not destination.parent.resolve().is_relative_to(root):
                            raise RuntimeError(f'Local media path escapes the download directory: {path}')
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        with archive.extractfile(entry) as source, tempfile.NamedTemporaryFile(
                                dir=destination.parent, delete=False) as output:
                            partial = Path(output.name)
                            try:
                                shutil.copyfileobj(source, output)
                                if output.tell() != entry.size:
                                    raise RuntimeError(f'Incomplete download for {path}')
                                output.close()
                                partial.replace(destination)
                            finally:
                                partial.unlink(missing_ok=True)
                        count += 1
                # Drain any tar padding before waiting for the sender to exit.
                while process.stdout.read(65536):
                    pass
            except tarfile.TarError as exc:
                errors.seek(0)
                detail = errors.read(2048).decode(errors='replace').strip()
                raise RuntimeError(detail or f'Incomplete archive: {exc}') from exc
            finally:
                process.stdout.close()
            if process.wait() != 0:
                errors.seek(0)
                detail = errors.read(2048).decode(errors='replace').strip()
                raise RuntimeError(detail or 'Adelaine download failed')
        return count

    def start_preview(self, log):
        command = shlex.join(('bash', '-c', PREVIEW, 'preview', str(PREVIEW_WIDTH), str(PREVIEW_HEIGHT)))
        return subprocess.Popen([*self.ssh_args(), command], stdout=subprocess.PIPE,
                                stderr=log)


def render_photo(path, width, height):
    if shutil.which('ffmpeg') is None:
        from PIL import Image

        with Image.open(path) as photo:
            photo.thumbnail((width, height))
            rgb = photo.convert('RGB')
            return f'P6\n{rgb.width} {rgb.height}\n255\n'.encode() + rgb.tobytes()
    result = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(path), '-vf',
                             f'scale={width}:{height}:force_original_aspect_ratio=decrease',
                             '-frames:v', '1', '-c:v', 'ppm', '-f', 'image2pipe', 'pipe:1'],
                            capture_output=True, timeout=15, check=False)
    if result.returncode or not result.stdout.startswith(b'P6\n'):
        raise RuntimeError(result.stderr.decode(errors='replace').strip() or 'Cannot render photo')
    return result.stdout

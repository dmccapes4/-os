"""Camera-only BLE commands; no Wi-Fi or arbitrary execution."""
import base64
import hashlib
import logging
from pathlib import Path
import re
import socket
import subprocess

ROOT = Path('/var/lib/adelaine')
CHUNK = 240
LOG = logging.getLogger(__name__)


def image_info(ident=None):
    ident = ident or (ROOT / 'latest_id').read_text().strip()
    if not re.fullmatch(r'[1-9][0-9]*', ident):
        raise ValueError('invalid image id')
    path = ROOT / 'images' / (ident + '.jpg')
    if path.is_symlink():
        raise ValueError('image must be a stored file')
    data = path.read_bytes()
    if not data:
        raise ValueError('stored image is empty')
    return f'ok image-info id={ident} bytes={len(data)} sha256={hashlib.sha256(data).hexdigest()}'


def handle_command(command):
    try:
        if command in ('status', 'device-status', 'ping'):
            ident = (ROOT / 'latest_id').read_text().strip() if (ROOT / 'latest_id').exists() else 'none'
            return f'ok status host={socket.gethostname()} latest={ident} transport=ble mode=camera'
        if command in ('capture', 'snapshot'):
            previous = (ROOT / 'latest_id').read_text().strip() if (ROOT / 'latest_id').exists() else None
            result = subprocess.run(['/usr/local/sbin/adelaine-device', 'capture'], capture_output=True, text=True, timeout=50)
            if result.returncode:
                detail = (result.stderr or result.stdout or f'exit {result.returncode}').strip()
                LOG.warning('Local capture failed: %s', detail)
                timed_out = re.search(r'timed out after ([0-9.]+) seconds', detail)
                if timed_out:
                    return f'err capture camera frame timed out after {timed_out[1]}s; no new image confirmed'
                return 'err capture ' + detail.removeprefix('err ')[-250:]
            published = re.findall(r'^' + re.escape(str(ROOT / 'images')) + r'/([1-9][0-9]*)\.jpg$', result.stdout, re.M)
            if len(published) != 1:
                raise ValueError('capture did not publish an image id')
            ident = published[0]
            if ident == previous:
                raise ValueError('capture returned without publishing a new image')
            image_info(ident)  # A successful response must name a complete stored file.
            return 'ok capture id=' + ident
        match = re.fullmatch(r'image-info(?: ([1-9][0-9]*))?', command)
        if match:
            return image_info(match[1])
        match = re.fullmatch(r'image-chunk ([1-9][0-9]*) ([0-9]+)(?: ([0-9]+))?', command)
        if match:
            ident, offset, size = match.groups()
            offset, size = int(offset), int(size or CHUNK)
            if not 1 <= size <= CHUNK:
                raise ValueError(f'chunk size must be 1-{CHUNK}')
            path = ROOT / 'images' / (ident + '.jpg')
            if path.is_symlink():
                raise ValueError('image must be a stored file')
            total = path.stat().st_size
            if not 0 <= offset <= total:
                raise ValueError('offset exceeds stored image')
            with path.open('rb') as stream:
                stream.seek(offset)
                data = stream.read(size)
            return (f'ok image-chunk id={ident} offset={offset} eof={int(offset+len(data)==total)} '
                    + 'data=' + base64.b64encode(data).decode())
        return 'err camera service: use status, capture, image-info or image-chunk'
    except subprocess.TimeoutExpired as exc:
        LOG.warning('Local capture result unknown: %s', exc)
        return 'err capture result unknown: capture utility timed out; capture was not repeated'
    except (OSError, ValueError) as exc:
        return 'err camera ' + str(exc)[-250:]

"""Camera-only BLE commands; no Wi-Fi or arbitrary execution."""
import base64
import hashlib
import logging
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import threading

ROOT = Path('/var/lib/adelaine')
PROC = Path('/proc')
USB = Path('/sys/bus/usb/devices')
CHUNK = 240
LOG = logging.getLogger(__name__)
CAPTURE_LOCK = threading.Lock()
THUMBNAIL_LOCK = threading.Lock()


def boot_status():
    # Filesystem-only diagnostics: no USB reset/probe, network or camera open.
    try:
        boot = (PROC / 'sys/kernel/random/boot_id').read_text().strip()
        if not re.fullmatch(r'[a-f0-9-]{36}', boot):
            boot = 'unknown'
    except OSError:
        boot = 'unknown'
    try:
        uptime = str(max(0, int(float((PROC / 'uptime').read_text().split()[0]))))
    except (OSError, ValueError, IndexError, OverflowError):
        uptime = 'unknown'
    interfaces = 0
    for path in USB.glob('*/bInterfaceClass'):
        try:
            interfaces += path.read_text().strip().lower() == '0e'
        except OSError:
            pass  # A device can disappear while sysfs is being read.
    return f'boot={boot} uptime_s={uptime} usb_video_interfaces={interfaces}'


def image_path(ident, thumbnail=False):
    if not re.fullmatch(r'[1-9][0-9]*', ident):
        raise ValueError('invalid image id')
    source = ROOT / 'images' / (ident + '.jpg')
    if source.is_symlink():
        raise ValueError('image must be a stored file')
    if not source.is_file() or not source.stat().st_size:
        raise ValueError('stored image is missing or empty')
    if not thumbnail:
        return source
    directory = ROOT / 'thumbnails'
    directory.mkdir(exist_ok=True)
    cached = directory / (ident + '.jpg')
    if cached.is_symlink():
        raise ValueError('thumbnail must be a stored file')
    if cached.is_file() and cached.stat().st_size:
        return cached
    if not THUMBNAIL_LOCK.acquire(blocking=False):
        raise ValueError('thumbnail generation busy; request not queued')
    try:
        with tempfile.NamedTemporaryFile(dir=directory, prefix='.' + ident + '-', suffix='.jpg', delete=False) as temporary:
            staging = Path(temporary.name)
        try:
            result = subprocess.run([
                'ffmpeg', '-nostdin', '-y', '-hide_banner', '-loglevel', 'error',
                '-i', str(source), '-vf',
                "scale=w='min(320,iw)':h='min(240,ih)':force_original_aspect_ratio=decrease",
                '-frames:v', '1', '-q:v', '6', '-threads', '1', '-f', 'image2', str(staging),
            ], capture_output=True, text=True, timeout=10)
            if result.returncode or not staging.stat().st_size:
                raise ValueError('thumbnail generation failed: ' + (result.stderr.strip()[-160:] or 'no JPEG produced'))
            staging.replace(cached)
        except subprocess.TimeoutExpired as exc:
            raise ValueError('thumbnail generation timed out after 10s') from exc
        finally:
            staging.unlink(missing_ok=True)
    finally:
        THUMBNAIL_LOCK.release()
    return cached


def image_info(ident=None, thumbnail=False):
    ident = ident or (ROOT / 'latest_id').read_text().strip()
    path = image_path(ident, thumbnail)
    data = path.read_bytes()
    if not data:
        raise ValueError('stored image is empty')
    kind = 'thumbnail' if thumbnail else 'image'
    return f'ok {kind}-info id={ident} bytes={len(data)} sha256={hashlib.sha256(data).hexdigest()}'


def capture():
    # Do not queue a second physical capture behind a client that may time out.
    # The native utility still owns coordination with the scheduled worker.
    if not CAPTURE_LOCK.acquire(blocking=False):
        return 'err capture busy; request not queued and no new capture started'
    try:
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
        image_info(ident)
        return 'ok capture id=' + ident
    finally:
        CAPTURE_LOCK.release()


def handle_command(command):
    try:
        if command in ('status', 'device-status', 'ping'):
            ident = (ROOT / 'latest_id').read_text().strip() if (ROOT / 'latest_id').exists() else 'none'
            return f'ok status host={socket.gethostname()} latest={ident} transport=ble mode=camera ' + boot_status()
        match = re.fullmatch(r'image-list(?: ([1-9][0-9]*))?', command)
        if match:
            before = int(match[1]) if match[1] else None
            ids = sorted((int(p.stem) for p in (ROOT / 'images').glob('*.jpg')
                          if re.fullmatch(r'[1-9][0-9]*', p.stem) and not p.is_symlink()
                          and p.is_file() and p.stat().st_size
                          and (before is None or int(p.stem) < before)), reverse=True)
            page = []
            for ident in ids[:16]:
                candidate = page + [str(ident)]
                if len(','.join(candidate)) > 400:
                    break
                page = candidate
            return f'ok image-list ids={",".join(page)} more={int(len(ids) > len(page))}'
        if command in ('capture', 'snapshot'):
            return capture()
        match = re.fullmatch(r'(image|thumbnail)-info(?: ([1-9][0-9]*))?', command)
        if match:
            return image_info(match[2], match[1] == 'thumbnail')
        match = re.fullmatch(r'(image|thumbnail)-chunk ([1-9][0-9]*) ([0-9]+)(?: ([0-9]+))?', command)
        if match:
            kind, ident, offset, size = match.groups()
            offset, size = int(offset), int(size or CHUNK)
            if not 1 <= size <= CHUNK:
                raise ValueError(f'chunk size must be 1-{CHUNK}')
            path = image_path(ident, kind == 'thumbnail')
            total = path.stat().st_size
            if not 0 <= offset <= total:
                raise ValueError('offset exceeds stored image')
            with path.open('rb') as stream:
                stream.seek(offset)
                data = stream.read(size)
            return (f'ok {kind}-chunk id={ident} offset={offset} eof={int(offset+len(data)==total)} '
                    + 'data=' + base64.b64encode(data).decode())
        return 'err camera service: use status, capture, image-info/chunk or thumbnail-info/chunk'
    except subprocess.TimeoutExpired as exc:
        LOG.warning('Local capture result unknown: %s', exc)
        return 'err capture result unknown: capture utility timed out; capture was not repeated'
    except (OSError, ValueError) as exc:
        return 'err camera ' + str(exc)[-250:]

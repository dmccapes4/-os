#!/usr/bin/env python3
"""Herrij image inbox: POST /image (ffmpeg normalize), GET /view and GET /image."""
import datetime as dt
import fcntl
import json
import os
import re
import subprocess
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

MAX_BYTES = 32 * 1024 * 1024
MAX_META_BYTES = 16 * 1024
SEQ = re.compile(r'^(\d{12})\.jpg$')
_DISPLAY_LOCK = threading.Lock()


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def parse_numago(raw: str | None) -> int:
    if raw is None:
        return 0
    value = int(raw)
    if value < 0:
        raise ValueError('numago must be >= 0')
    return value


def ffmpeg_jpeg(data: bytes) -> bytes:
    proc = subprocess.run(
        [
            'ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin',
            '-i', 'pipe:0', '-frames:v', '1', '-update', '1', '-q:v', '2', '-f', 'image2', 'pipe:1',
        ],
        input=data,
        capture_output=True,
        timeout=90,
        check=False,
    )
    if proc.returncode != 0:
        raise ValueError((proc.stderr or b'ffmpeg failed').decode(errors='replace')[:240])
    if not proc.stdout:
        raise ValueError('ffmpeg produced no image bytes')
    return proc.stdout


def display_settings() -> tuple[Path, int, int]:
    return (
        Path(os.environ.get('HERRIJ_FRAMEBUFFER', '/dev/fb0')),
        int(os.environ.get('HERRIJ_DISPLAY_WIDTH', '480')),
        int(os.environ.get('HERRIJ_DISPLAY_HEIGHT', '320')),
    )


def _unblank_fb(fbdev: Path) -> None:
    name = fbdev.name
    if not re.fullmatch(r'fb[0-9]+', name):
        return
    blank = Path(f'/sys/class/graphics/{name}/blank')
    if not blank.is_file():
        return
    try:
        blank.write_text('0')
    except OSError:
        pass


def boot_image_path() -> Path:
    return Path(os.environ.get('HERRIJ_BOOT_IMAGE', '/usr/local/lib/herrij-image/boot.png'))


def display_boot_image() -> None:
    path = boot_image_path()
    if path.is_file():
        display_image(path)


def display_image(path: Path) -> None:
    fbdev, width, height = display_settings()
    if not path.is_file():
        return
    vf = (
        f'scale={width}:{height}:force_original_aspect_ratio=decrease,'
        f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2'
    )
    with _DISPLAY_LOCK:
        _unblank_fb(fbdev)
        subprocess.run(
            [
                'ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin', '-y',
                '-i', str(path),
                '-vf', vf, '-pix_fmt', 'bgra', '-f', 'fbdev', str(fbdev),
            ],
            timeout=20,
            check=False,
        )


def sync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Store:
    def __init__(self, root: Path, volume_uuid: str, mount: Path):
        self.root = root
        self.volume_uuid = volume_uuid
        self.mount = mount
        self.lock = threading.RLock()
        self.state_path = root / '.state.json'

    def _ensure_layout(self) -> None:
        self.check_volume()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def check_volume(self) -> None:
        probe = self.mount / '.herrij-image-probe'
        if not self.mount.is_dir():
            raise RuntimeError(f'Backup mount missing: {self.mount}')
        with os.scandir(self.mount) as entries:
            next(entries, None)
        entries = json.loads(
            subprocess.check_output(
                ['findmnt', '-J', '-T', str(probe.parent), '-o', 'UUID,TARGET,OPTIONS'],
                text=True,
            )
        )['filesystems']
        info = next(
            (row for row in entries if row.get('uuid') == self.volume_uuid),
            None,
        )
        if info is None or info['target'] != str(self.mount):
            raise RuntimeError('backup USB is not mounted at the expected path/UUID')
        if 'ro' in info.get('options', '').split(','):
            raise RuntimeError('backup USB is read-only')

    def _load_state(self) -> dict:
        if self.state_path.is_file():
            return json.loads(self.state_path.read_text())
        return {'next_seq': 1, 'images': []}

    def _save_state(self, state: dict) -> None:
        tmp = self.state_path.with_suffix('.tmp')
        with tmp.open('w') as handle:
            json.dump(state, handle, ensure_ascii=False)
            handle.write('\n')
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, self.state_path)
        sync_dir(self.root)

    def _list_images(self) -> list[str]:
        names = []
        for path in self.root.glob('*.jpg'):
            if SEQ.fullmatch(path.name):
                names.append(path.name)
        return sorted(names)

    def _resolve_name(self, numago: int) -> str:
        names = self._list_images()
        if not names:
            raise FileNotFoundError('no images stored')
        index = len(names) - 1 - numago
        if index < 0:
            raise FileNotFoundError('numago is beyond the oldest stored image')
        return names[index]

    def ingest(self, raw: bytes) -> dict:
        if not raw:
            raise ValueError('empty body')
        if len(raw) > MAX_BYTES:
            raise ValueError(f'body exceeds {MAX_BYTES} bytes')
        jpeg = ffmpeg_jpeg(raw)
        with self.lock:
            self._ensure_layout()
            state = self._load_state()
            seq = int(state['next_seq'])
            name = f'{seq:012d}.jpg'
            temp = self.root / (name + '.tmp')
            final = self.root / name
            with temp.open('wb') as handle:
                handle.write(jpeg)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, final)
            sync_dir(self.root)
            meta = {
                'seq': seq,
                'filename': name,
                'bytes': len(jpeg),
                'stored_at': now(),
                'numago': 0,
            }
            state['next_seq'] = seq + 1
            state['images'] = self._list_images()
            self._save_state(state)
            final_path = final
        threading.Thread(target=display_image, args=(final_path,), daemon=True).start()
        return meta

    def describe(self, numago: int) -> dict:
        with self.lock:
            self._ensure_layout()
            name = self._resolve_name(numago)
            path = self.root / name
            seq = int(SEQ.fullmatch(name).group(1))
            return {
                'seq': seq,
                'filename': name,
                'bytes': path.stat().st_size,
                'stored_at': dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).isoformat(),
                'numago': numago,
                'count': len(self._list_images()),
            }

    def open_image(self, numago: int) -> tuple[Path, str]:
        with self.lock:
            self._ensure_layout()
            name = self._resolve_name(numago)
            return self.root / name, 'image/jpeg'

    def record_meta(self, body: dict) -> dict:
        if not isinstance(body, dict):
            raise ValueError('meta body must be a JSON object')
        event = body.get('event')
        if not isinstance(event, str) or not event.strip():
            raise ValueError('meta.event required')
        record = {
            'at': now(),
            'event': event.strip()[:120],
            'source': str(body.get('source', 'unknown'))[:80],
        }
        for key in ('host', 'device', 'detail', 'seq', 'bytes', 'usb', 'level'):
            if key in body:
                record[key] = body[key]
        line = json.dumps(record, ensure_ascii=False) + '\n'
        if len(line.encode()) > MAX_META_BYTES:
            raise ValueError('meta record too large')
        with self.lock:
            self._ensure_layout()
            path = self.root / 'meta.jsonl'
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                os.write(fd, line.encode())
                os.fsync(fd)
            finally:
                os.close(fd)
            sync_dir(self.root)
        return record


def handler(store: Store, token: str | None):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def setup(self):
            super().setup()
            self.connection.settimeout(45)

        def _authorized(self) -> bool:
            if not token:
                return True
            value = self.headers.get('Authorization', '')
            return value == f'Bearer {token}'

        def _query(self) -> dict[str, list[str]]:
            return parse_qs(urlparse(self.path).query)

        def _numago(self) -> int:
            raw = self._query().get('numago', [None])[0]
            return parse_numago(raw)

        def _json(self, code: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(data)

        def _file(self, path: Path, content_type: str) -> None:
            data = path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = urlparse(self.path).path
            if path == '/health':
                return self._json(HTTPStatus.OK, {'service': 'herrij-image', 'ok': True})
            if not self._authorized():
                return self._json(HTTPStatus.UNAUTHORIZED, {'error': 'authentication required'})
            try:
                numago = self._numago()
                if path == '/view':
                    image_path, content_type = store.open_image(numago)
                    return self._file(image_path, content_type)
                if path == '/image':
                    return self._json(HTTPStatus.OK, store.describe(numago))
            except FileNotFoundError as error:
                return self._json(HTTPStatus.NOT_FOUND, {'error': str(error)})
            except ValueError as error:
                return self._json(HTTPStatus.BAD_REQUEST, {'error': str(error)})
            except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
                return self._json(HTTPStatus.SERVICE_UNAVAILABLE, {'error': str(error)[:200]})
            return self._json(HTTPStatus.NOT_FOUND, {'error': 'unknown route'})

        def do_POST(self):
            path = urlparse(self.path).path
            if path not in ('/image', '/meta'):
                return self._json(HTTPStatus.NOT_FOUND, {'error': 'unknown route'})
            if not self._authorized():
                return self._json(HTTPStatus.UNAUTHORIZED, {'error': 'authentication required'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
                max_len = MAX_META_BYTES if path == '/meta' else MAX_BYTES
                if not 0 < length <= max_len:
                    raise ValueError(f'Content-Length must be 1..{max_len}')
                if self.headers.get('Transfer-Encoding'):
                    raise ValueError('Content-Length required')
                data = self.rfile.read(length)
                if len(data) != length:
                    raise ValueError('incomplete body')
                if path == '/meta':
                    record = store.record_meta(json.loads(data.decode()))
                    return self._json(HTTPStatus.CREATED, record)
                meta = store.ingest(data)
            except json.JSONDecodeError:
                return self._json(HTTPStatus.BAD_REQUEST, {'error': 'invalid JSON'})
            except ValueError as error:
                return self._json(HTTPStatus.BAD_REQUEST, {'error': str(error)[:200]})
            except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
                return self._json(HTTPStatus.SERVICE_UNAVAILABLE, {'error': str(error)[:200]})
            return self._json(HTTPStatus.CREATED, meta)

        def log_message(self, fmt, *args):
            return

    return Handler


def main():
    os.umask(0o077)
    root = Path(os.environ.get('HERRIJ_IMAGE_ROOT', '/mnt/backup/images'))
    mount = Path(os.environ.get('HERRIJ_BACKUP_MOUNT', '/mnt/backup'))
    volume_uuid = os.environ.get('HERRIJ_BACKUP_UUID', '5bf9648c-53d8-4142-affa-cefed4ba4a9f')
    port = int(os.environ.get('HERRIJ_IMAGE_PORT', '8333'))
    token_path = Path(os.environ.get('HERRIJ_IMAGE_TOKEN', str(Path.home() / '.config/herrij-image/token')))
    token = token_path.read_text().strip() if token_path.is_file() else None
    store = Store(root, volume_uuid, mount)
    store._ensure_layout()
    try:
        latest, _ = store.open_image(0)
        display_image(latest)
    except (FileNotFoundError, OSError):
        display_boot_image()
    lockfile = (root / '.service.lock').open('a')
    fcntl.flock(lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
    ThreadingHTTPServer(('0.0.0.0', port), handler(store, token)).serve_forever()


if __name__ == '__main__':
    main()
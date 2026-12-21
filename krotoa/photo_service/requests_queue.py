"""Durable single-photo requests. Delivery is at most once; no shell commands."""
import json
from pathlib import Path
import re
import secrets
import threading
import time


def photo_options(data):
    """Fixed camera operations only; no command, URL or filesystem arguments."""
    if not isinstance(data, dict) or set(data) - {'action', 'image_id', 'before', 'thumbnail'}:
        raise ValueError('Unknown photo request options')
    action = data.get('action', 'thumbnail')
    if action not in ('latest', 'thumbnail', 'capture', 'list'):
        raise ValueError('Unknown photo action')
    result = {'action': action}
    for key in ('image_id', 'before'):
        value = data.get(key)
        if value is not None:
            if not isinstance(value, str) or not re.fullmatch('[1-9][0-9]{0,19}', value):
                raise ValueError('Invalid photo cursor or ID')
            if (key == 'image_id' and action not in ('latest', 'thumbnail')) or (key == 'before' and action != 'list'):
                raise ValueError('Photo option does not apply to this action')
            result[key] = value
    if 'thumbnail' in data:
        if not isinstance(data['thumbnail'], bool) or action not in ('latest', 'capture', 'thumbnail'):
            raise ValueError('Invalid thumbnail option')
        result['thumbnail'] = data['thumbnail']
    return result


class RequestQueue:
    def __init__(self, root, write, namespace='.requests'):
        self.root = Path(root) / namespace
        self.root.mkdir(exist_ok=True, mode=0o700)
        self.write = write
        self.changed = threading.Condition()
        self.listener = threading.BoundedSemaphore(1)

    def path(self, ident):
        if not re.fullmatch('[a-f0-9]{32}', ident):
            raise ValueError('Invalid request id')
        return self.root / (ident + '.json')

    def _read(self, path):
        job = json.loads(path.read_text())
        if job['state'] in ('pending', 'running') and job['expires_at'] < time.time():
            job.update(state='failed', error='Request expired; no automatic repeat')
            self.write(path, job)
        return job

    def create(self, options=None):
        options = {'action': 'photo'} if options is None else photo_options(options)
        with self.changed:
            for path in self.root.glob('*.json'):
                job = self._read(path)
                if job['state'] in ('pending', 'running') and {key: job[key] for key in ('action', 'image_id', 'before', 'thumbnail') if key in job} == options:
                    return job  # Repeated button taps do not launch repeated AP sessions.
            job = {'id': secrets.token_hex(16), **options, 'state': 'pending',
                   'created_at': time.time(), 'expires_at': time.time() + 600}
            self.write(self.path(job['id']), job)
            self.changed.notify_all()
            return job

    def read(self, ident):
        with self.changed:
            return self._read(self.path(ident))

    def claim(self):
        with self.changed:
            for path in sorted(self.root.glob('*.json'), key=lambda p: p.stat().st_mtime):
                job = self._read(path)
                if job['state'] == 'pending':
                    job.update(state='running', dispatched_at=time.time(), expires_at=time.time() + 600)
                    self.write(path, job)
                    return job
        return None

    def finish(self, ident, result):
        with self.changed:
            job = self._read(self.path(ident))
            if job['state'] != 'running':
                return job
            if result.get('state') == 'complete' and job['action'] == 'list':
                catalog = result.get('catalog', {})
                ids = catalog.get('ids')
                if not isinstance(ids, list) or len(ids) > 16 or any(not isinstance(ident, str) or not re.fullmatch('[1-9][0-9]{0,19}', ident) for ident in ids) or not isinstance(catalog.get('more'), bool):
                    raise ValueError('Invalid photo catalog')
                job.update(state='complete', catalog={'ids': ids, 'more': catalog['more']})
            elif result.get('state') == 'complete' and re.fullmatch('[a-f0-9]{64}', result.get('photo_id', '')):
                job.update(state='complete', photo_id=result['photo_id'])
            elif result.get('state') == 'failed':
                job.update(state='failed', error=str(result.get('error', 'Retrieval failed'))[:500])
            else:
                raise ValueError('Invalid request result')
            job['finished_at'] = time.time()
            self.write(self.path(ident), job)
            return job

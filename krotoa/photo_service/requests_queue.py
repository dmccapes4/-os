"""Durable single-photo requests. Delivery is at most once; no shell commands."""
import json
from pathlib import Path
import re
import secrets
import threading
import time


class RequestQueue:
    def __init__(self, root, write):
        self.root = Path(root) / '.requests'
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

    def create(self):
        with self.changed:
            for path in self.root.glob('*.json'):
                job = self._read(path)
                if job['state'] in ('pending', 'running'):
                    return job  # Repeated button taps do not launch repeated AP sessions.
            job = {'id': secrets.token_hex(16), 'action': 'photo', 'state': 'pending',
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
            if result.get('state') == 'complete' and re.fullmatch('[a-f0-9]{64}', result.get('photo_id', '')):
                job.update(state='complete', photo_id=result['photo_id'])
            elif result.get('state') == 'failed':
                job.update(state='failed', error=str(result.get('error', 'Retrieval failed'))[:500])
            else:
                raise ValueError('Invalid request result')
            job['finished_at'] = time.time()
            self.write(self.path(ident), job)
            return job

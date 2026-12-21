#!/usr/bin/env python3
"""Request one LTE/BLE photo operation and verify a returned image locally."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.request
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'krotoa/photo_service'))
from requests_queue import photo_options


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['latest', 'thumbnail', 'capture', 'list'], default='thumbnail', nargs='?')
    parser.add_argument('--id')
    parser.add_argument('--before')
    parser.add_argument('--thumbnail', action='store_true')
    parser.add_argument('--no-wait', action='store_true')
    parser.add_argument('--url', default='https://krotoa.dylanmccapes.systems')
    parser.add_argument('--token-file', type=Path, default=Path.home()/'.config/krotoa-photos/token')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if not args.url.startswith('https://'):
        parser.error('verified HTTPS is required')
    token = args.token_file.read_text().strip()
    def http(route, data=None):
        request = urllib.request.Request(args.url.rstrip('/') + route,
                    data=json.dumps(data).encode() if data is not None else None,
                    headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json',
                             'User-Agent': 'KangarooPouchPhotos/1.0'})
        return urllib.request.urlopen(request, timeout=30)
    options = {'action': args.action}
    if args.id: options['image_id'] = args.id
    if args.before: options['before'] = args.before
    if args.thumbnail: options['thumbnail'] = True
    prefix = '/photos/pouch/requests'
    with http(prefix, photo_options(options)) as response:
        job = json.load(response)
    print('Request ' + job['id'] + ': ' + job['state'], flush=True)
    if args.no_wait:
        return
    deadline = time.monotonic() + 610
    while job['state'] in ('pending', 'running'):
        if time.monotonic() >= deadline:
            raise TimeoutError('Request did not finish; it was not resubmitted')
        time.sleep(2)
        with http(prefix + '/' + job['id']) as response:
            job = json.load(response)
    if job['state'] != 'complete':
        raise RuntimeError(job.get('error', 'Photo request failed'))
    if 'catalog' in job:
        print(json.dumps(job['catalog'], indent=2))
        return
    with http('/photos/' + job['photo_id'] + '/image') as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != job['photo_id']:
        raise ValueError('Downloaded upload checksum mismatch')
    destination = args.output or Path.home()/'Pictures/adelaine'/ (job['photo_id'] + '.jpg')
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix('.tmp')
    temporary.write_bytes(data)
    temporary.replace(destination)
    print('Verified photo saved: ' + str(destination))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)

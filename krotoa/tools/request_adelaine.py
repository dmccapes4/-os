#!/usr/bin/env python3
"""Request one photo through Krotoa's authenticated HTTPS inbox."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import sys
import urllib.error
import urllib.request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='https://krotoa.dylanmccapes.systems')
    parser.add_argument('--token-file', type=Path, default=Path.home() / '.config/krotoa-photos/token')
    parser.add_argument('--output', type=Path, default=Path.home() / 'dev/images/adelaine_remote')
    parser.add_argument('--no-wait', action='store_true')
    args = parser.parse_args()
    token = args.token_file.read_text().strip()
    def request(path, data=None):
        req = urllib.request.Request(args.url.rstrip('/') + path, data=data,
                                     headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json',
                                              'User-Agent': 'KrotoaPhoto/1.0', 'Accept': 'application/json'})
        return urllib.request.urlopen(req, timeout=30)
    with request('/photos/requests', b'{}') as response:
        job = json.load(response)
    print('Request ' + job['id'], flush=True)
    if args.no_wait:
        return
    deadline = time.monotonic() + 650
    while job['state'] in ('pending', 'running'):
        if time.monotonic() > deadline:
            raise TimeoutError('Phone did not finish; inspect request ' + job['id'])
        time.sleep(3)
        with request('/photos/requests/' + job['id']) as response:
            job = json.load(response)
    if job['state'] != 'complete':
        raise RuntimeError(job.get('error', 'Photo request failed'))
    with request('/photos/' + job['photo_id'] + '/image') as response:
        data = response.read(16 * 1024 * 1024 + 1)
    if hashlib.sha256(data).hexdigest() != job['photo_id']:
        raise ValueError('Downloaded photo checksum mismatch')
    args.output.mkdir(parents=True, exist_ok=True)
    path = args.output / (job['photo_id'] + '.jpg')
    temp = path.with_suffix('.part')
    temp.write_bytes(data)
    temp.replace(path)
    print('Saved ' + str(path))


if __name__ == '__main__':
    try:
        main()
    except urllib.error.HTTPError as exc:
        detail = 'Cloudflare cannot reach the workstation origin' if exc.code == 522 else str(exc.reason)
        print(f'Photo request failed: HTTP {exc.code}: {detail}', file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f'Photo request failed: {exc}', file=sys.stderr)
        sys.exit(1)

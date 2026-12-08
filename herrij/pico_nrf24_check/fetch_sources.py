#!/usr/bin/env python3
"""Retrieve the exact approved upstream sources recorded in sources.json."""
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
import urllib.request

w = Path(__file__).resolve().parent
cache = w / 'cache'
cache.mkdir(exist_ok=True)
for name, source in json.loads((w / 'sources.json').read_text()).items():
    archive = cache / (name + '.tar.gz')
    if not archive.exists():
        url = f'https://codeload.github.com/{source["repository"]}/tar.gz/{source["commit"]}'
        with urllib.request.urlopen(url, timeout=60) as response:
            archive.write_bytes(response.read())
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == source['archive_sha256'], name
    target = cache / name if name != 'tinyusb' else cache / 'pico-sdk/lib/tinyusb'
    if target.exists() and any(target.iterdir()):
        print(f'{name}: archive verified, extracted cache already present')
        continue
    if target.exists():
        target.rmdir()
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        with tarfile.open(archive) as tar:
            tar.extractall(temp, filter='data')
        entries = list(Path(temp).iterdir())
        assert len(entries) == 1 and entries[0].is_dir()
        entries[0].rename(target)
    print(f'{name}: extracted {source["commit"]}')

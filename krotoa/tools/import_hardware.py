#!/usr/bin/env python3
"""Verify the retained hardware bundle, or import from an explicit recovered rootfs."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

workspace = Path(__file__).resolve().parents[1]
target = workspace / 'artifacts/reference/hardware'
release = json.loads((workspace / 'config/build.json').read_text())['kernel_release']

def digest(path):
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source', type=Path, help='Explicit recovered rootfs to import; default verifies the retained bundle without changing its provenance')
args = parser.parse_args()
if args.source is None:
    manifest = json.loads((workspace / 'config/hardware_inputs.json').read_text())
    for row in manifest['files']:
        path = target / row['path']
        if not path.is_file() or path.stat().st_size != row['bytes'] or digest(path) != row['sha256']:
            raise SystemExit(f'Retained hardware input missing or changed: {path}')
    print(f"Verified {len(manifest['files'])} retained hardware files; provenance unchanged.")
    raise SystemExit(0)
source = args.source.resolve(strict=True)

# These are required, separately recovered charging modules; never mix versions.
expected = {
    'rt9426a_readonly.ko': '266e0a4f9eba1bb13a3ee563f059eaf175850f43643d5c7c46aff59ff1733089',
    'bq25890_charger.ko': '95d909d14e7b0f996af1a2c78de52ff3e49070b46e1a10e821d5357ffd43ca6c',
}
for name, sha in expected.items():
    assert digest(source / f'usr/lib/modules/{release}/updates/kangaroo/{name}') == sha, name

records = []
for directory in (f'usr/lib/modules/{release}', 'usr/lib/firmware'):
    for file in sorted((source / directory).rglob('*')):
        if file.is_dir():
            continue
        relative = file.relative_to(source)
        # Historical firmware experiments and audio assets are not base OS inputs.
        if str(relative).startswith('usr/lib/firmware/kangaroo/'):
            continue
        if file.is_symlink():
            raise RuntimeError(f'Review symlink before importing: {file}')
        checksum = digest(file)
        copied = target / relative
        copied.parent.mkdir(parents=True, exist_ok=True)
        if copied.exists():
            assert digest(copied) == checksum, copied
        else:
            shutil.copyfile(file, copied)
            copied.chmod(0o644)
        assert digest(copied) == checksum
        records.append({'path': str(relative), 'bytes': file.stat().st_size, 'sha256': checksum})
manifest = {
    'source': str(source), 'kernel_release': release,
    'status': 'recovered_binary_reference_not_rebuilt_from_complete_source',
    'hardware_verified_on_krotoa': False,
    'identity_or_application_files_imported': False,
    'excluded': ['usr/lib/firmware/kangaroo/**'],
    'files': records,
}
(workspace / 'config/hardware_inputs.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(f'Imported and verified {len(records)} hardware files, {sum(r["bytes"] for r in records):,} bytes.')

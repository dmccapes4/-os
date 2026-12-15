#!/usr/bin/env python3
"""Stage one verified ARM64 engine and an editable project; never flash an OS."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import urllib.request
import zipfile


def digest(path, algorithm='sha256'):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh-project', action='store_true', help='Repackage source before deployment')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    out = root/'artifacts/godot-workbench-4.3'
    out.mkdir(exist_ok=True)
    source = root.parents[1]/'star_learning/solar_system_explorer/game'
    if not (source/'project.godot').exists():
        raise SystemExit('Solar System Explorer source not found')
    manifest_path = out/'manifest.json'
    old = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    if args.refresh_project and (out/'device-installation.log').exists():
        raise SystemExit('Already-deployed bundle is immutable; create a new release instead')
    engine = out/'godot'
    url = 'https://github.com/godotengine/godot-builds/releases/download/4.3-stable/'
    archive = 'Godot_v4.3-stable_linux.arm64.zip'
    if old and engine.exists():
        if digest(engine) != old['files']['godot']['sha256']:
            raise SystemExit('Staged engine changed; refusing reuse')
        expected = old['official_zip_sha512']
    else:
        sums = urllib.request.urlopen(url+'SHA512-SUMS.txt', timeout=30).read().decode()
        expected = next(line.split()[0] for line in sums.splitlines() if line.split()[-1].lstrip('*') == archive)
        (out/'SHA512-SUMS.txt').write_text(sums)
        zip_path = out/archive
        with urllib.request.urlopen(url+archive, timeout=120) as response, zip_path.open('wb') as stream:
            shutil.copyfileobj(response, stream)
        if digest(zip_path, 'sha512') != expected:
            raise SystemExit('Official Godot archive checksum mismatch')
        temporary = out/'godot.part'
        with zipfile.ZipFile(zip_path) as z:
            member = next(n for n in z.namelist() if n.endswith('linux.arm64'))
            with z.open(member) as src, temporary.open('wb') as dst:
                shutil.copyfileobj(src, dst)
        temporary.chmod(0o755)
        os.replace(temporary, engine)
        zip_path.unlink()
    project = out/'solar_system_explorer.tar'
    refreshed = args.refresh_project or not project.exists()
    if refreshed:
        def include(info):
            if any(p in ('.godot', '.git', '__pycache__', '.env') for p in Path(info.name).parts):
                return None
            if not (info.isfile() or info.isdir()):
                raise ValueError('Project contains a link or special file: '+info.name)
            return info
        temporary = project.with_suffix('.part.tar')
        with tarfile.open(temporary, 'w') as t:
            t.add(source, arcname='solar_system_explorer', filter=include)
        os.replace(temporary, project)
    elif old and digest(project) != old['files'][project.name]['sha256']:
        raise SystemExit('Staged project changed; use --refresh-project intentionally')
    files = {p.name: {'bytes': p.stat().st_size, 'sha256': digest(p)} for p in (engine, project)}
    manifest = {'engine_version': '4.3.stable.official', 'architecture': 'aarch64',
                'official_zip_url': url+archive, 'official_zip_sha512': expected,
                'project_source': str(source), 'renderer': 'gl_compatibility',
                'device_installed': False, 'files': files}
    if refreshed:
        manifest['project_source_commit'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip()
        manifest['project_packaged_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
        manifest['source_note'] = 'Working-tree snapshot; archive SHA256 identifies exact source and assets, excluding import caches.'
        (out/'source-changes.patch').write_bytes(subprocess.check_output(['git', 'diff', '--', 'solar_system_explorer/game'], cwd=source.parents[1]))
    else:
        for key in ('project_source_commit', 'project_packaged_at', 'source_note'):
            if key in old: manifest[key] = old[key]
    manifest_path.write_text(json.dumps(manifest, indent=2)+'\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()

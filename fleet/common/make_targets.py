#!/usr/bin/env python3
"""List Makefile targets without executing recipes or rewriting the Makefile.

Also assigns each target one of three categories so the UI can show them
grouped: FLEET (our devices), KALI (recon and defensive tools) and SYSTEM
(utilities and health checks).
"""
import json
from pathlib import Path
import re
import subprocess
import sys


CATEGORIES = ('FLEET', 'KALI', 'SYSTEM')

# A target's category is decided in this order:
# 1. A `## CATEGORY: NAME` comment immediately above the target definition.
# 2. The target's name prefix (longest match wins).
# 3. SYSTEM as the fallback.
_PREFIX_RULES = (
    ('kali_',       'KALI'),
    ('nmap',        'KALI'),
    ('recon_',      'KALI'),
    ('scan_',       'KALI'),
    ('wifi-scan',   'KALI'),
    ('bettercap',   'KALI'),
    ('adelaine',    'FLEET'),
    ('fleet_',      'FLEET'),
    ('minnakht',    'FLEET'),
    ('krotoa',      'FLEET'),
    ('lightbringer','FLEET'),
    ('kangaroo',    'FLEET'),
    ('heuristic',   'FLEET'),
    ('qwen',        'FLEET'),   # local LLM chat to a fleet device
    ('hello_',      'SYSTEM'),
)
_NAME_RE = re.compile(r'^([A-Za-z][A-Za-z0-9_-]*)\s*:(?![=:])')


def _parse(directory):
    """Return (sorted targets, {target: category}) from the Makefile tree."""
    result = subprocess.run(['make', '-rRqp', '--no-print-directory', '-C', str(directory)],
                            capture_output=True, text=True, timeout=8)
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stderr.strip() or 'Cannot read Makefile')
    names = set()
    file_source = {}   # target -> the mk file it was defined in (if the dump tells us)
    current_file = None
    for line in result.stdout.splitlines():
        if line.startswith('# ') and '/scripts/' in line and line.endswith('.mk'):
            current_file = line.split()[-1]
        elif line.startswith('.PHONY:'):
            names.update(line.split()[1:])
        else:
            match = _NAME_RE.match(line)
            if match:
                target = match.group(1)
                names.add(target)
                file_source.setdefault(target, current_file)
    hidden = {'Makefile', 'makefile', 'GNUmakefile',
              'list', 'menu', 'categories', 'targets', 'help',
              'chmod-scripts', 'edit-tools', 'all', 'clean', 'default'}
    names = sorted(n for n in names
                   if re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', n)
                   and not n.startswith('btn-')
                   and n not in hidden)

    # Explicit `## CATEGORY: NAME` comments in any Makefile under the scripts dir.
    explicit = {}
    for mk in sorted(Path(directory).glob('*.mk')) + sorted(Path(directory).glob('Makefile')):
        try:
            text = mk.read_text(errors='replace')
        except OSError:
            continue
        pending_cat = None
        for raw in text.splitlines():
            marker = re.match(r'##\s*CATEGORY\s*:\s*([A-Z]+)\s*$', raw)
            if marker:
                pending_cat = marker.group(1).upper()
                continue
            target = _NAME_RE.match(raw)
            if target and pending_cat:
                explicit[target.group(1)] = pending_cat
                pending_cat = None
            elif raw.strip() and not raw.startswith('#'):
                pending_cat = None

    category = {}
    for n in names:
        if n in explicit and explicit[n] in CATEGORIES:
            category[n] = explicit[n]
            continue
        hit = next((cat for prefix, cat in _PREFIX_RULES if n.startswith(prefix)), None)
        if hit:
            category[n] = hit
            continue
        src = file_source.get(n, '') or ''
        if src.endswith('/fleet.mk'): category[n] = 'FLEET'
        elif src.endswith('/kali.mk'): category[n] = 'KALI'
        else: category[n] = 'SYSTEM'
    return names, category


def targets(directory='/scripts'):
    names, _ = _parse(directory)
    return names


def categorized(directory='/scripts'):
    """Return {'FLEET': [...], 'KALI': [...], 'SYSTEM': [...]} with each list sorted."""
    names, category = _parse(directory)
    out = {c: [] for c in CATEGORIES}
    for n in names:
        out[category.get(n, 'SYSTEM')].append(n)
    return out


if __name__ == '__main__':
    try:
        directory = next((a for a in sys.argv[1:] if not a.startswith('--')), '/scripts')
        if '--categorized' in sys.argv:
            data = categorized(directory)
            if '--json' in sys.argv:
                print(json.dumps(data))
            else:
                for cat in CATEGORIES:
                    print(f'{cat}:')
                    for n in data[cat]:
                        print('  ' + n)
        else:
            names = targets(directory)
            if '--json' in sys.argv:
                print(json.dumps(names))
            else:
                print('Available commands (make -C /scripts TARGET):')
                print('\n'.join('  ' + n for n in names))
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

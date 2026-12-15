#!/usr/bin/env python3
"""List Makefile targets without executing recipes or rewriting the Makefile."""
import json
from pathlib import Path
import re
import subprocess
import sys

def targets(directory='/scripts'):
    result=subprocess.run(['make','-rRqp','--no-print-directory','-C',str(directory)],capture_output=True,text=True,timeout=8)
    if result.returncode not in (0,1):
        raise RuntimeError(result.stderr.strip() or 'Cannot read Makefile')
    names=set()
    for line in result.stdout.splitlines():
        if line.startswith('.PHONY:'):
            names.update(line.split()[1:])
        elif re.match(r'^[A-Za-z][A-Za-z0-9_-]*:(?![=:])',line):
            names.add(line.split(':',1)[0])
    return sorted(n for n in names if re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*',n) and not n.startswith('btn-') and n not in ('Makefile','makefile','GNUmakefile'))

if __name__=='__main__':
    try:
        names=targets(sys.argv[1] if len(sys.argv)>1 else '/scripts')
        if '--json' in sys.argv:print(json.dumps(names))
        else:
            print('Available commands (make -C /scripts TARGET):')
            print('\n'.join('  '+n for n in names))
    except (OSError,RuntimeError,subprocess.SubprocessError) as exc:
        print(str(exc),file=sys.stderr);sys.exit(1)

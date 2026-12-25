#!/usr/bin/env python3
"""Build a private portable manager with verified device installers, not operator keys."""
import argparse
import json
import os
from pathlib import Path
import shutil
import tarfile
from backend import check_archive


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();os.umask(0o077)
    root=args.output/'fleet-workshop'
    if root.exists():raise ValueError('Choose an unused output directory')
    here=Path(__file__).resolve().parent
    if args.output.resolve().is_relative_to(here.parents[1]):raise ValueError('Keep private installers outside Git')
    root.mkdir(parents=True,mode=0o700)
    for folder in (here,here.parent/'blessh'):
        shutil.copytree(folder,root/'fleet'/folder.name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    (root/'bundles').mkdir(mode=0o700)
    devices=[]
    for archive in args.stage.glob('*.tar.gz'):
        peer=archive.name.removesuffix('.tar.gz')
        check_archive(archive,peer)
        shutil.copyfile(archive,root/'bundles'/archive.name)
        (root/'bundles'/archive.name).chmod(0o600);devices.append(peer)
    for profile in ('lightbringer','minnakht'):
        path=root/('install-'+profile+'.sh')
        path.write_text('#!/bin/sh\nset -eu\nroot=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\n'
                        'sh "$root/fleet/manager/install.sh" '+profile+'\n'
                        'exec "$HOME/.local/bin/fleet-manager"'+(' --fullscreen' if profile=='minnakht' else '')+'\n')
        path.chmod(0o700)
    path=root/'recover-gadget.sh'
    path.write_text('#!/bin/sh\nset -eu\nroot=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\n'
                    'exec python3 "$root/fleet/manager/app.py" --profile gadget --bundles "$root/bundles" "$@"\n')
    path.chmod(0o700)
    path=root/'install-gadget-recovery.sh'
    path.write_text('#!/bin/sh\nset -eu\nroot=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\n'
                    'exec sh "$root/fleet/manager/install.sh" gadget\n')
    path.chmod(0o700)
    (root/'CONTENTS.json').write_text(json.dumps({'device_bundles':devices,'operator_private_keys_included':False,
                                                'deployed':False},indent=2)+'\n')
    archive=args.output/'fleet-workshop-private.tar.gz'
    with tarfile.open(archive,'w:gz') as tar:tar.add(root,arcname='fleet-workshop')
    archive.chmod(0o600)
    print(archive)


if __name__=='__main__':main()

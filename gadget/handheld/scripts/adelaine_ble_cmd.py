#!/usr/bin/env python3
"""Compatibility command names, implemented entirely through blessh SSH."""
import argparse
from pathlib import Path
import shlex
import subprocess
import sys
sys.path.insert(0, '/opt/fleet-blessh/current/fleet/blessh')
from fleet_ssh import Camera, ssh_args

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command'); parser.add_argument('--output')
    parser.add_argument('--timeout', type=float, default=60)
    parser.add_argument('--name', default='adelaine')
    args = parser.parse_args()
    if args.command in ('image-pull', 'pull-image'):
        print(Camera(args.name).retrieve(output=args.output)); return 0
    parts = shlex.split(args.command)
    aliases = {'home':'connect-home', 'hotspot':'connect-hotspot'}
    allowed = {'status', 'device-status', 'start', 'camera-start', 'camera-stop', 'camera-interval',
               'screen-on', 'screen-off', 'screen-toggle', 'grafo-connect', 'scan', 'disconnect',
               'led-on', 'led-off', 'led-toggle', 'ble-on', 'ble-off', 'connect-home', 'connect-hotspot'}
    if not parts or aliases.get(parts[0], parts[0]) not in allowed:
        raise ValueError('Unsupported device control')
    parts[0] = aliases.get(parts[0], parts[0])
    return subprocess.call(ssh_args(args.name) + [shlex.join(['/usr/local/sbin/adelaine-ctl', *parts])], timeout=args.timeout)

if __name__ == '__main__':
    raise SystemExit(main())

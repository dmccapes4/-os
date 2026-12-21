#!/usr/bin/env python3
"""Minnakht's fleet directory, normal SSH/tmux terminals, and local control page."""
import argparse
from datetime import datetime, timezone
import html
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
from urllib.parse import parse_qs

HERE = Path(__file__).resolve().parent
CONFIG = Path.home() / '.config/fleet'
CACHE = Path.home() / '.cache/fleet'
BLE = Path(os.environ.get('FLEET_BLE_DIR', '/opt/fleet-ble'))
PYTHON = Path.home() / '.local/share/minnakht-venv/bin/python'


def devices():
    path = CONFIG / 'devices.json'
    return json.loads((path if path.exists() else HERE / 'devices.json').read_text())


def command(args, timeout=12):
    """Keep diagnostics and exit codes; missing tools are visible in the UI."""
    try:
        result = subprocess.run(args, text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=timeout)
        return result.stdout + (f'\nExit status: {result.returncode}\n' if result.returncode else '')
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f'{shlex.join(args)}: {exc}\n'


def scan():
    result = subprocess.run([str(PYTHON), str(BLE / 'client.py'), '--scan', '--timeout', '10'],
                            text=True, capture_output=True, timeout=20)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'BLE scan failed')
    found = json.loads(result.stdout)
    CACHE.mkdir(parents=True, exist_ok=True)
    record = {'at': datetime.now(timezone.utc).isoformat(), 'devices': found}
    temp = CACHE / 'ble.json.tmp'
    temp.write_text(json.dumps(record, indent=2) + '\n')
    temp.replace(CACHE / 'ble.json')
    return record


def ssh_args(name, transport, terminal=True):
    peer = devices()[name]
    if 'user' not in peer:
        raise ValueError(f'{name}: {peer["role"]}; no Linux SSH endpoint configured')
    args = ['ssh', '-o', 'StrictHostKeyChecking=yes', '-o', f'HostKeyAlias=fleet-{name}',
            '-o', 'ConnectTimeout=20', '-o', 'ControlMaster=auto', '-o', 'ControlPersist=120',
            '-o', f'ControlPath={CACHE}/ssh-%C']
    if transport == 'ble':
        proxy = [str(PYTHON), str(BLE / 'client.py'), name]
        cache = CACHE / 'ble.json'
        if cache.exists():
            # An observation is only a connection hint, never an admission list.
            observations = json.loads(cache.read_text())['devices']
            matches = [d for d in observations if (d.get('name') or '').casefold() == name.casefold()]
            if len(matches) == 1:
                proxy += ['--address', matches[0]['address']]
        args += ['-o', f'ProxyCommand={shlex.join(proxy)}']
        host = name
    else:
        host = peer.get('host', name + '.local')
    if terminal:
        args.append('-t')
    args.append(f'{peer["user"]}@{host}')
    if terminal:
        args += ['tmux', 'new-session', '-A', '-s', peer.get('session', 'fleet')]
    return args


def terminal(name, transport, window=False):
    CACHE.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(CACHE, 0o700)
    args = ssh_args(name, transport)
    if window:
        subprocess.Popen(['xterm', '-T', f'{name} / {transport}', '-fa', 'DejaVu Sans Mono',
                          '-fs', '12', '-hold', '-e', *args], start_new_session=True)
    else:
        return subprocess.call(args)


def status():
    checks = [('Bluetooth', ['bluetoothctl', 'show']), ('USB devices', ['lsusb']),
              ('Addresses', ['ip', '-brief', 'address']),
              ('Storage', ['findmnt', '-o', 'TARGET,SOURCE,FSTYPE,AVAIL,USE%']),
              ('Bluetooth peripherals', ['bluetoothctl', 'devices'])]
    return '\n'.join(f'{title}\n{command(args)}' for title, args in checks)


def serve(port):
    token = secrets.token_urlsafe(32)
    output = 'No scan yet. Scanning is explicit; the hub does not poll radios in the background.'
    apps = {'terminal': ['xterm', '-e', 'tmux', 'new-session', '-A', '-s', 'fleet'],
            'files': ['pcmanfm', str(Path.home())], 'bluetooth': ['blueman-manager'],
            'keyboard': ['onboard'], 'editor': ['mousepad'], 'pdf': ['zathura'],
            'browser': ['badwolf', f'http://127.0.0.1:{port}/']}

    class Handler(BaseHTTPRequestHandler):
        def valid_host(self):
            return self.headers.get('Host') in (f'127.0.0.1:{port}', f'localhost:{port}')

        def do_GET(self):
            if not self.valid_host():
                self.send_error(403)
                return
            if self.path != '/':
                self.send_error(404)
                return
            def button(action, label, name='', transport='ble'):
                fields = {'token': token, 'action': action, 'name': name, 'transport': transport}
                return '<form method="post">' + ''.join(
                    f'<input type="hidden" name="{k}" value="{html.escape(v, quote=True)}">'
                    for k, v in fields.items()) + f'<button>{html.escape(label)}</button></form>'
            rows = []
            for name, peer in devices().items():
                controls = (button('term', 'BLE terminal', name) + button('term', 'Network terminal', name, 'ssh')
                            if 'user' in peer else '<span>No Linux terminal adapter</span>')
                rows.append(f'<article><h2>{html.escape(name)}</h2><p>{html.escape(peer["role"])}</p>{controls}</article>')
            body = ('<!doctype html><html lang="en"><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    '<title>Minnakht fleet hub</title><style>'
                    'body{font:18px sans-serif;margin:1em;background:#151a20;color:#eee}'
                    'form{display:inline-block;margin:.2em}button{font:inherit;padding:.6em}'
                    'article{border:1px solid #657581;border-radius:.4em;padding:.6em;margin:.4em;display:inline-block;vertical-align:top;width:43%}h2{margin:.4em 0}'
                    'pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px}'
                    '</style><h1>Minnakht</h1><p>Fleet terminals and local tools. BLE needs no Wi-Fi.</p>'
                    + button('scan', 'Scan fleet BLE') + button('status', 'Radios, USB and storage')
                    + ''.join(button('app', label.title(), label) for label in apps)
                    + '<pre>' + html.escape(output) + '</pre>' + ''.join(rows) + '</html>')
            data = body.encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            nonlocal output
            if not self.valid_host() or self.path != '/':
                self.send_error(403)
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 4096:
                    raise ValueError('Invalid form length')
                values = parse_qs(self.rfile.read(length).decode(), strict_parsing=True)
                get = lambda key: values.get(key, [''])[0]
                if not secrets.compare_digest(get('token'), token):
                    self.send_error(403)
                    return
                if get('action') == 'scan':
                    output = json.dumps(scan(), indent=2)
                elif get('action') == 'status':
                    output = status()
                elif get('action') == 'term' and get('transport') in ('ble', 'ssh'):
                    terminal(get('name'), get('transport'), window=True)
                    output = f'Terminal opened for {get("name")}; connection errors remain visible there.'
                elif get('action') == 'app' and get('name') in apps:
                    subprocess.Popen(apps[get('name')], start_new_session=True)
                    output = f'Opened {get("name")}.'
                else:
                    raise ValueError('Unknown action')
            except (ValueError, KeyError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                output = f'Error: {exc}'
            self.send_response(303)
            self.send_header('Location', '/')
            self.end_headers()

    print(f'Minnakht hub: http://127.0.0.1:{port}/', flush=True)
    HTTPServer(('127.0.0.1', port), Handler).serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('list')
    commands.add_parser('scan')
    commands.add_parser('status')
    term = commands.add_parser('term')
    term.add_argument('name')
    term.add_argument('--transport', choices=['ble', 'ssh'], default='ble')
    term.add_argument('--window', action='store_true')
    server = commands.add_parser('serve')
    server.add_argument('--port', type=int, default=8769)
    args = parser.parse_args()
    if args.action == 'list':
        print(json.dumps(devices(), indent=2, ensure_ascii=False))
    elif args.action == 'scan':
        print(json.dumps(scan(), indent=2))
    elif args.action == 'status':
        print(status())
    elif args.action == 'term':
        return terminal(args.name, args.transport, args.window)
    elif args.action == 'serve':
        serve(args.port)
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (KeyError, ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f'Fleet: {exc}', file=sys.stderr)
        raise SystemExit(1)

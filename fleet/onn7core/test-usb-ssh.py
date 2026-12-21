#!/usr/bin/env python3
"""Exercise the actual ARM64 server in an isolated QEMU test container."""
import os
from pathlib import Path
import shlex
import shutil
import socket
import subprocess
import time

assert os.environ.get('ONN_SSH_TEST_CONTAINER') == '1', 'Run make ssh-check in its test container'
qemu = '/usr/bin/qemu-aarch64-static'
subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', '/tmp/test-key'], check=True)
os.makedirs('/root/.ssh', mode=0o700)
shutil.copyfile('/tmp/test-key.pub', '/root/.ssh/authorized_keys')
os.chmod('/root/.ssh/authorized_keys', 0o600)
subprocess.run([qemu, '/dropbearmulti', 'dropbearkey', '-t', 'ed25519', '-f', '/tmp/host-key'],
               check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def listener():
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    sock.listen()
    sock.settimeout(10)
    return sock


# Inetd mode avoids QEMU's cross-architecture self-reexec limitation.
with listener() as sock, open('/tmp/server.log', 'wb') as log:
    port = sock.getsockname()[1]
    client = subprocess.Popen([
        'ssh', '-p', str(port), '-i', '/tmp/test-key', '-o', 'BatchMode=yes',
        '-o', 'ConnectTimeout=5', '-o', 'StrictHostKeyChecking=accept-new',
        '-o', 'UserKnownHostsFile=/tmp/known_hosts', 'root@127.0.0.1',
        'printf arm64-key-auth-ok'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    connection, _ = sock.accept()
    with connection:
        server = subprocess.Popen([
            qemu, '/dropbearmulti', 'dropbear', '-i', '-r', '/tmp/host-key', '-j', '-k'],
            stdin=connection, stdout=connection, stderr=log)
        output, error = client.communicate(timeout=15)
        server.wait(timeout=10)
    assert client.returncode == 0 and output == b'arm64-key-auth-ok', (
        error.decode(), Path('/tmp/server.log').read_text())
    print('PASS: ARM64 public-key authentication and command execution')

# Read the boot script's real options, changing only the local test endpoints.
line = next(line for line in Path('/source/init').read_text().splitlines()
            if line.startswith('dropbear '))
args = shlex.split(line[:-1] if line.endswith('&') else line)[1:]
with listener() as reservation:
    port = reservation.getsockname()[1]
args[args.index('-p') + 1] = f'127.0.0.1:{port}'
args[args.index('-P') + 1] = '/tmp/listener.pid'
with open('/tmp/listener.log', 'wb') as log:
    server = subprocess.Popen([qemu, '/dropbearmulti', 'dropbear', *args], stderr=log)
    try:
        connected = False
        for _ in range(30):
            if server.poll() is not None:
                break
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=0.2):
                    connected = True
                break
            except OSError:
                time.sleep(0.1)
        assert connected, Path('/tmp/listener.log').read_text()
        print('PASS: actual startup options open the SSH listener')
    finally:
        if server.poll() is None:
            server.terminate()
        server.wait(timeout=5)

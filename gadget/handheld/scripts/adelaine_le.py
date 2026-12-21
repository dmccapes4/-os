"""Explicit LE transport using the installed BlueZ gatttool; no background scan.

Used on the dual-mode Pi where BlueZ Device.Connect selects BR/EDR and fails.
Addresses come from BLE service discovery. All handles are discovered per connection.
"""
import os
import re
import subprocess
import sys
import time
CMD_UUID = "a1e10002-ade1-4000-8000-00000000ade1"
STATUS_UUID = "a1e10003-ade1-4000-8000-00000000ade1"


class ReadError(ConnectionError):
    """An ATT read completed with an error; the command may still have run."""


class Bluetooth:
    def __init__(self, address, attempts=3, connect_timeout=20):
        if not re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}', address):
            raise ValueError('invalid Adelaine Bluetooth address')
        self.attempts = attempts
        self.connect_timeout = connect_timeout
        self.address = address
        self.process = None

    def exchange(self, command, pattern, timeout=15):
        import select
        self.process.stdin.write((command + '\n').encode())
        self.process.stdin.flush()
        received = bytearray()
        output = ''
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not select.select([self.process.stdout], [], [], 0.5)[0]:
                continue
            data = os.read(self.process.stdout.fileno(), 4096)
            if not data:
                raise ConnectionError('BLE connection closed')
            received.extend(data)
            # Escape sequences, UTF-8 and hex replies can span pipe reads.
            output = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', received.decode(errors='replace'))
            failure = re.search(r'(?:^|[\r\n])([^\r\n]*(?:[Ee]rror:|[Ff]ailed:)[^\r\n]*)[\r\n]', output)
            if failure:
                message = failure[1].strip()[-300:]
                if 'Characteristic value/descriptor read failed:' in message:
                    raise ReadError(message)
                raise ConnectionError(message)
            match = re.search(pattern, output)
            if match:
                return output, match
            if len(output) > 65536:
                raise ValueError('Unexpected BLE output')
        # Do not include the echoed command arguments: legacy callers can send
        # network credentials. Explicit ATT errors above retain their reason.
        raise TimeoutError('BLE timed out waiting for ' + command.split()[0])

    def __enter__(self):
        # BlueZ can briefly retain the previous LE link after a client exits.
        # Retry opening only; never replay a command that may already have run.
        for attempt in range(self.attempts):
            try:
                self.open()
                return self
            except (ConnectionError, TimeoutError) as error:
                self.close()
                if attempt == self.attempts - 1:
                    raise
                print(f'BLE connection failed: {error}. Opening again '
                      f'({attempt + 2}/{self.attempts}); no command sent.', file=sys.stderr, flush=True)
                time.sleep(1)
            except Exception:
                self.close()
                raise

    def __exit__(self, *_):
        self.close()

    def open(self):
        # One explicit LE connection survives the Wi-Fi switch. Generic BlueZ
        # Connect selects BR/EDR on this dual-mode Pi. No background scanner.
        self.process = subprocess.Popen(
            ['gatttool', '-b', self.address, '-t', 'public', '-I'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
        self.exchange('connect', r'Connection successful', timeout=self.connect_timeout)
        self.exchange('mtu 512', r'MTU was exchanged successfully')
        output, _ = self.exchange('characteristics', '(?s)(?=.*' + CMD_UUID + ')(?=.*' + STATUS_UUID + ').+')
        found = re.findall(r'char value handle\s*[:=]\s*(0x[0-9a-f]+), uuid: ([0-9a-f-]+)', output)
        handles = {uuid: handle for handle, uuid in found}
        if CMD_UUID not in handles or STATUS_UUID not in handles:
            raise RuntimeError('Adelaine command/status characteristic missing')
        self.command_handle = handles[CMD_UUID]
        self.status_handle = handles[STATUS_UUID]

    def command(self, command, expected, timeout=85):
        deadline = time.monotonic() + timeout
        self.write_command(command, min(15, timeout))
        read_errors = 0
        while time.monotonic() < deadline:
            try:
                reply = self.read_status(min(15, deadline - time.monotonic()))
            except ReadError:
                read_errors += 1
                if read_errors >= 3:
                    raise
                # Retry the completed read, never the command write. In
                # particular a capture must not be submitted twice.
                time.sleep(0.25)
                continue
            if reply.startswith('ok running') or reply == 'ok idle':
                time.sleep(0.25)
                continue
            if reply.startswith(expected):
                return reply
            if reply.startswith('err'):
                raise RuntimeError(reply)
            time.sleep(1)
        raise TimeoutError('Adelaine did not confirm ' + command.split()[0])

    def write_command(self, command, timeout):
        self.exchange('char-write-req ' + self.command_handle + ' ' + command.encode().hex(),
                      r'Characteristic value was written successfully', timeout=timeout)

    def read_status(self, timeout):
        _, match = self.exchange('char-read-hnd ' + self.status_handle,
                                r'Characteristic value/descriptor: ([0-9a-f ]+)[\r\n]', timeout=timeout)
        return bytes.fromhex(match[1]).decode()

    def close(self):
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=3)
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None

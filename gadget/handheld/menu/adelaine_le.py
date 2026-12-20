"""Explicit LE transport using the installed BlueZ gatttool.

Used on the dual-mode Pi where BlueZ Device.Connect selects BR/EDR and fails.
The caller supplies the peer's address. Discover handles on each connection.
"""
import os
import re
import subprocess
import time
CMD_UUID = "a1e10002-ade1-4000-8000-00000000ade1"
STATUS_UUID = "a1e10003-ade1-4000-8000-00000000ade1"


def connected_status(address):
    """Use an existing BlueZ GATT link if it already owns the ATT channel."""
    try:
        import dbus
    except ImportError:
        return None

    try:
        bus = dbus.SystemBus()
        manager = dbus.Interface(bus.get_object('org.bluez', '/'), 'org.freedesktop.DBus.ObjectManager')
        objects = manager.GetManagedObjects(timeout=4)
        device = next((path for path, interfaces in objects.items()
                       if (properties := interfaces.get('org.bluez.Device1'))
                       and str(properties.get('Address', '')).lower() == address.lower()
                       and properties.get('Connected')), None)
        if device is None:
            return None
        interface = 'org.bluez.GattCharacteristic1'
        characteristics = {str(info[interface]['UUID']): path for path, info in objects.items()
                           if path.startswith(device + '/') and interface in info}
        if CMD_UUID not in characteristics or STATUS_UUID not in characteristics:
            return None
        command = dbus.Interface(bus.get_object('org.bluez', characteristics[CMD_UUID]), interface)
        status = dbus.Interface(bus.get_object('org.bluez', characteristics[STATUS_UUID]), interface)
        command.WriteValue(dbus.ByteArray(b'status'), dbus.Dictionary({'type': 'request'}, signature='sv'), timeout=4)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            reply = bytes(status.ReadValue(dbus.Dictionary({}, signature='sv'), timeout=3)).decode()
            if reply.startswith('ok status '):
                return reply
            time.sleep(0.25)
    except dbus.DBusException:
        return None
    return None


class Bluetooth:
    def __init__(self, address):
        if not re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}', address):
            raise ValueError('invalid Adelaine Bluetooth address')
        self.address = address
        self.process = None

    def exchange(self, command, pattern, timeout=15):
        import select
        self.process.stdin.write((command + '\n').encode())
        self.process.stdin.flush()
        output = ''
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not select.select([self.process.stdout], [], [], 0.5)[0]:
                continue
            data = os.read(self.process.stdout.fileno(), 4096)
            if not data:
                raise ConnectionError('BLE connection closed')
            output += re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', data.decode(errors='replace'))
            match = re.search(pattern, output)
            if match:
                return output, match
            if 'Error:' in output or 'connect error:' in output:
                raise ConnectionError(output.strip()[-200:])
            if len(output) > 65536:
                raise ValueError('Unexpected BLE output')
        raise TimeoutError('BLE timed out waiting for ' + command.split()[0])

    def __enter__(self):
        # BlueZ can briefly retain the previous LE link after a client exits.
        # Retry opening only; never replay a command that may already have run.
        for attempt in range(3):
            try:
                self.open()
                return self
            except (ConnectionError, TimeoutError):
                self.close()
                if attempt == 2:
                    raise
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
        self.exchange('connect', r'Connection successful', timeout=20)
        output, _ = self.exchange('characteristics', '(?s)(?=.*' + CMD_UUID + ')(?=.*' + STATUS_UUID + ').+')
        found = re.findall(r'char value handle\s*[:=]\s*(0x[0-9a-f]+), uuid: ([0-9a-f-]+)', output)
        handles = {uuid: handle for handle, uuid in found}
        if CMD_UUID not in handles or STATUS_UUID not in handles:
            raise RuntimeError('Adelaine command/status characteristic missing')
        self.command_handle = handles[CMD_UUID]
        self.status_handle = handles[STATUS_UUID]

    def command(self, command, expected, timeout=85):
        self.exchange('char-write-req ' + self.command_handle + ' ' + command.encode().hex(),
                      r'Characteristic value was written successfully')
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            _, match = self.exchange('char-read-hnd ' + self.status_handle,
                                     r'Characteristic value/descriptor: ([0-9a-f ]+)[\r\n]')
            reply = bytes.fromhex(match[1]).decode()
            if reply.startswith('ok running') or reply == 'ok idle':
                time.sleep(0.25)
                continue
            if reply.startswith(expected):
                return reply
            if reply.startswith('err'):
                raise RuntimeError(reply)
            time.sleep(1)
        raise TimeoutError('Adelaine did not confirm ' + command.split()[0])

    def close(self):
        if self.process is not None:
            try:
                self.process.stdin.write(b'disconnect\nexit\n')
                self.process.stdin.flush()
            except BrokenPipeError:
                pass
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                try:
                    self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None

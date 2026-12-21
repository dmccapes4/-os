"""Opening retries must not replay an already-submitted BLE command."""
from pathlib import Path
import re
import subprocess
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from adelaine_le import Bluetooth, ReadError


class StatusReads(unittest.TestCase):
    def client_with_output(self, pieces):
        client = Bluetooth('AA:BB:CC:DD:EE:FF')
        # Exercise actual pipe reads, including escape sequences split between
        # writes, without requiring a radio on the test machine.
        script = ('import os, sys, time\nsys.stdin.buffer.readline()\n'
                  f'for piece in {pieces!r}:\n os.write(1, piece); time.sleep(.02)\n')
        client.process = subprocess.Popen([sys.executable, '-u', '-c', script],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, bufsize=0)
        self.addCleanup(client.close)
        return client

    def test_read_failure_keeps_the_actual_att_reason(self):
        client = self.client_with_output([
            b'[LE]> \r\x1b[0;', b'31mCharacteristic value/descriptor read failed: ',
            b'Attribute can\'t be read\x1b[0m\r\n'])
        with self.assertRaisesRegex(ReadError, "Attribute can't be read"):
            client.exchange('char-read-hnd 0x0003', r'Characteristic value/descriptor: (.*)\n', timeout=2)

    def test_split_ansi_and_hex_reply_is_complete(self):
        client = self.client_with_output([b'\x1b[0;', b'32mCharacteristic value/descriptor: 6f ',
                                          b'6b 20 63 61 70 74 75 72 65\x1b[0', b'm\n'])
        _, match = client.exchange('char-read-hnd 0x0003',
                                   r'Characteristic value/descriptor: ([0-9a-f ]+)[\r\n]', timeout=2)
        self.assertEqual(bytes.fromhex(match[1]), b'ok capture')

    def test_capture_retries_only_the_read(self):
        client = Bluetooth('AA:BB:CC:DD:EE:FF')
        client.command_handle, client.status_handle = '0x0002', '0x0003'
        match = re.match('(.*)', b'ok capture id=8'.hex())
        with patch.object(client, 'exchange', side_effect=[('', None), ReadError('read failed'), ('', match)]) as exchange, patch('adelaine_le.time.sleep'):
            self.assertEqual(client.command('capture', 'ok capture'), 'ok capture id=8')
        commands = [call.args[0] for call in exchange.call_args_list]
        self.assertEqual(sum(command.startswith('char-write-req') for command in commands), 1)
        self.assertEqual(commands[1:], ['char-read-hnd 0x0003'] * 2)

    def test_read_failure_retries_are_bounded_without_recapture(self):
        client = Bluetooth('AA:BB:CC:DD:EE:FF')
        client.command_handle, client.status_handle = '0x0002', '0x0003'
        with patch.object(client, 'exchange', side_effect=[('', None)] + [ReadError('read failed')] * 3) as exchange, patch('adelaine_le.time.sleep'):
            with self.assertRaises(ReadError):
                client.command('capture', 'ok capture')
        self.assertEqual(exchange.call_count, 4)

class ConnectionRetries(unittest.TestCase):
    def test_transient_open_error_retries_before_command(self):
        client=Bluetooth('AA:BB:CC:DD:EE:FF')
        with patch.object(client,'open',side_effect=[ConnectionError('busy'),None]) as opening, patch.object(client,'close'), patch.object(client,'command',return_value='ok') as command, patch('adelaine_le.time.sleep'):
            with client as connected:
                self.assertEqual(connected.command('camera-start','ok'),'ok')
        self.assertEqual(opening.call_count,2)
        command.assert_called_once()

    def test_command_error_is_not_replayed(self):
        client=Bluetooth('AA:BB:CC:DD:EE:FF')
        with patch.object(client,'open') as opening, patch.object(client,'close'), patch.object(client,'command',side_effect=TimeoutError('reply missing')) as command:
            with self.assertRaises(TimeoutError):
                with client as connected:
                    connected.command('screen-toggle','ok')
        opening.assert_called_once()
        command.assert_called_once()

    def test_open_retries_are_bounded(self):
        client=Bluetooth('AA:BB:CC:DD:EE:FF')
        with patch.object(client,'open',side_effect=ConnectionError('unavailable')) as opening, patch.object(client,'close'), patch('adelaine_le.time.sleep'):
            with self.assertRaises(ConnectionError):
                with client:
                    self.fail('No connection should be returned')
        self.assertEqual(opening.call_count,3)

if __name__=='__main__':unittest.main()

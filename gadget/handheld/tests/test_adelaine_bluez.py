"""The D-Bus transport must retain the camera's no-replay and link ownership rules."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from adelaine_bluez import Bluetooth


class BlueZClientTests(unittest.TestCase):
    def client(self):
        client = Bluetooth('AA:BB:CC:DD:EE:FF')
        client.dbus = SimpleNamespace(DBusException=RuntimeError, ByteArray=bytes, String=str)
        client.command_characteristic = Mock()
        client.status_characteristic = Mock()
        return client

    def test_capture_write_failure_is_never_replayed(self):
        client = self.client()
        client.command_characteristic.WriteValue.side_effect = RuntimeError('link lost')
        with self.assertRaisesRegex(ConnectionError, 'link lost'):
            client.command('capture', 'ok capture', timeout=1)
        client.command_characteristic.WriteValue.assert_called_once()
        client.status_characteristic.ReadValue.assert_not_called()

    def test_camera_status_roundtrip_uses_public_gatt_methods(self):
        client = self.client()
        client.status_characteristic.ReadValue.return_value = b'ok capture id=8'
        self.assertEqual(client.command('capture', 'ok capture', timeout=1), 'ok capture id=8')
        client.command_characteristic.WriteValue.assert_called_once_with(b'capture', {'type': 'request'}, timeout=1)

    def test_close_preserves_preexisting_connection(self):
        client = self.client()
        client.device, client.bus = Mock(), Mock()
        device, bus = client.device, client.bus
        client.close()
        device.Disconnect.assert_not_called()
        bus.close.assert_called_once()

    def test_close_disconnects_only_owned_connection(self):
        client = self.client()
        client.device, client.bus = Mock(), Mock()
        device, bus = client.device, client.bus
        client.owned_connection = True
        client.close()
        device.Disconnect.assert_called_once_with(timeout=3)
        bus.close.assert_called_once()

    def test_att_read_retry_does_not_repeat_capture_write(self):
        client = self.client()
        client.status_characteristic.ReadValue.side_effect = [RuntimeError('Operation failed with ATT error: 0x0e'), b'ok capture id=8']
        with patch('adelaine_le.time.sleep'):
            self.assertEqual(client.command('capture', 'ok capture', timeout=1), 'ok capture id=8')
        client.command_characteristic.WriteValue.assert_called_once()
        self.assertEqual(client.status_characteristic.ReadValue.call_count, 2)

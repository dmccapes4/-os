"""Opening retries must not replay an already-submitted BLE command."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from adelaine_le import Bluetooth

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

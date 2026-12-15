"""Exercise failure paths that previously stranded the radio controls."""
import importlib.machinery
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
def load(name, filename):
    loader = importlib.machinery.SourceFileLoader(name, str(ROOT / 'bin' / filename))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module

net = load('adelaine_net', 'adelaine-net')
grafo = load('grafo_connect', 'adelaine-grafo-connect')

class NetworkControls(unittest.TestCase):
    def test_scan_retries_driver_busy_and_includes_unsaved_network(self):
        replies = [RuntimeError('wpa_cli scan: FAIL'), 'OK',
                   'bssid / frequency / signal level / flags / ssid\n'
                   'aa:bb:cc:dd:ee:ff\t2412\t-42\t[WPA2-PSK]\tNew Cafe']
        with patch.object(net, 'ready'), patch.object(net.time, 'sleep'), patch.object(net, 'wpa', side_effect=replies):
            self.assertEqual(net.scan_rows()[0][4], 'New Cafe')

    def test_failed_connection_restores_all_saved_profiles(self):
        calls = []
        def wpa(*args):
            calls.append(args)
            if args == ('list_networks',):
                return 'network id / ssid / bssid / flags\n4\tNew Cafe\tany\t'
            if args == ('status',):
                raise RuntimeError('driver disconnected')
            return 'OK'
        with patch.object(net, 'scan_rows', return_value=[['a','2412','-40','WPA2','New Cafe']]), patch.object(net, 'wpa', side_effect=wpa):
            with self.assertRaisesRegex(RuntimeError, 'driver disconnected'):
                net.connect('New Cafe')
        self.assertIn(('select_network', '4'), calls)
        self.assertEqual(calls[-1], ('enable_network', 'all'))

    def test_unknown_visible_network_requests_credentials(self):
        with patch.object(net, 'scan_rows', return_value=[['a','2412','-40','WPA2','New Cafe']]), patch.object(net, 'wpa', return_value='network id / ssid / bssid / flags'):
            with self.assertRaisesRegex(RuntimeError, 'Credentials are not saved for New Cafe'):
                net.connect('New Cafe')

    def test_bluetoothctl_zero_exit_does_not_claim_keyboard_connected(self):
        with patch.object(grafo.Path, 'read_text', return_value='GRAFO_MAC=D1:E0:4C:41:A2:6D\n'), patch.object(grafo.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout='Connected: no', stderr='')), patch.object(grafo.time, 'sleep'):
            with self.assertRaisesRegex(RuntimeError, 'Grafo not connected'):
                grafo.main()

if __name__ == '__main__':
    unittest.main()

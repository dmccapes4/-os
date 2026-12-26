"""Wi-Fi borrowing and scp orchestration with a simulated radio; no hardware."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import fleet_files  # noqa: E402

loader = importlib.machinery.SourceFileLoader('fleet_wifi', str(HERE / 'fleet-wifi'))
spec = importlib.util.spec_from_loader('fleet_wifi', loader)
fleet_wifi = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode, saved = True, sys.dont_write_bytecode
loader.exec_module(fleet_wifi)
sys.dont_write_bytecode = saved


class Radio:
    def __init__(self, log, on=False, ssid=None, known=('Home',)):
        self.log, self.is_on, self.ssid, self.known = log, on, ssid, set(known)

    def radio(self): return self.is_on
    def current(self): return self.ssid
    def on(self): self.log.append('on'); self.is_on = True
    def off(self): self.log.append('off'); self.is_on = False; self.ssid = None
    def forget(self, ident): self.log.append('forget'); self.known.discard(ident)

    def add(self, ssid, key, remember):
        self.log.append('add')
        self.known.add(ssid)
        return ssid

    def join(self, ssid):
        if ssid not in self.known:
            raise fleet_wifi.WifiError('No saved network named ' + ssid)
        self.log.append('join')
        self.ssid = ssid


class LeaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.log = []
        for name, value in {
                'STATE': Path(tmp.name), 'arm': lambda m: self.log.append('arm'),
                'disarm': lambda: self.log.append('disarm'), 'addresses': lambda: ['192.168.1.9']}.items():
            patch = mock.patch.object(fleet_wifi, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_timer_is_armed_before_radio_and_wifi_goes_off_again(self):
        radio = Radio(self.log)
        answer = fleet_wifi.up(radio, 'Home', 15)
        self.assertEqual(answer['addresses'], ['192.168.1.9'])
        self.assertLess(self.log.index('arm'), self.log.index('on'))
        fleet_wifi.down(radio)
        self.assertFalse(radio.is_on)
        self.assertIsNone(fleet_wifi.read_lease())

    def test_failed_join_turns_wifi_back_off(self):
        radio = Radio(self.log)
        with self.assertRaises(fleet_wifi.WifiError):
            fleet_wifi.up(radio, 'Unknown', 15)
        self.assertFalse(radio.is_on)
        self.assertIsNone(fleet_wifi.read_lease())

    def test_wifi_already_on_that_network_is_left_alone(self):
        radio = Radio(self.log, on=True, ssid='Home')
        self.assertFalse(fleet_wifi.up(radio, 'Home', 15)['borrowed'])
        fleet_wifi.down(radio)
        self.assertEqual(self.log, [])
        self.assertTrue(radio.is_on)

    def test_wifi_in_use_elsewhere_is_not_moved(self):
        radio = Radio(self.log, on=True, ssid='Office')
        with self.assertRaisesRegex(fleet_wifi.WifiError, 'Office'):
            fleet_wifi.up(radio, 'Home', 15)
        self.assertEqual(self.log, [])

    def test_second_request_keeps_the_original_state(self):
        radio = Radio(self.log)
        fleet_wifi.up(radio, 'Home', 15)
        fleet_wifi.up(radio, 'Home', 30)
        fleet_wifi.down(radio)
        self.assertFalse(radio.is_on)

    def test_new_network_is_forgotten_unless_remembered(self):
        radio = Radio(self.log)
        fleet_wifi.up(radio, 'Cafe', 15, 'long-enough')
        fleet_wifi.down(radio)
        self.assertNotIn('Cafe', radio.known)
        fleet_wifi.up(radio, 'Cafe', 15, 'long-enough', remember=True)
        fleet_wifi.down(radio)
        self.assertIn('Cafe', radio.known)

    def test_failed_restore_keeps_lease_and_timer(self):
        radio = Radio(self.log)
        fleet_wifi.up(radio, 'Home', 15)
        radio.off = mock.Mock(side_effect=fleet_wifi.WifiError('stuck'))
        with self.assertRaises(fleet_wifi.WifiError):
            fleet_wifi.down(radio)
        self.assertIsNotNone(fleet_wifi.read_lease())
        self.assertNotIn('disarm', self.log)

    def test_known_wpa_vector(self):
        # IEEE 802.11i test vector.
        self.assertEqual(fleet_wifi.psk('IEEE', 'password'),
                         'f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e')


class TransferTests(unittest.TestCase):
    config = {'identity_file': '/k', 'known_hosts_file': '/h',
              'peers': {'gadget': {'user': 'kali', 'radio_name': 'wifi-extender-c26'}}}

    def go(self, up=None, scp=0, down=None, **kwargs):
        calls = []

        def fake(argv, **options):
            calls.append((argv, options))
            if argv[0] == 'scp':
                return subprocess.CompletedProcess(argv, scp)
            answer = (down or {'restored': True}) if argv[-1].endswith(' down') else \
                     (up or {'addresses': ['192.168.1.9'], 'borrowed': True})
            return subprocess.CompletedProcess(argv, 0, json.dumps(answer), '')

        said = []
        with mock.patch.object(fleet_files.subprocess, 'run', fake):
            try:
                fleet_files.transfer('gadget', 'get', '/a', '/b', self.config, ssid='Home', say=said.append, **kwargs)
                error = None
            except fleet_files.NudgeError as exc:
                error = exc
        kinds = ['scp' if a[0] == 'scp' else a[-1].split('fleet-wifi ')[1].split()[0] for a, _ in calls]
        return kinds, calls, said, error

    def test_wakes_copies_then_settles(self):
        kinds, calls, _, error = self.go()
        self.assertEqual(kinds, ['up', 'scp', 'down'])
        self.assertIsNone(error)
        scp = calls[1][0]
        self.assertIn('HostKeyAlias=fleet-gadget', scp)
        self.assertIn('StrictHostKeyChecking=yes', scp)
        self.assertEqual(scp[-2:], ['kali@192.168.1.9:/a', '/b'])

    def test_failed_copy_still_settles(self):
        kinds, _, _, error = self.go(scp=1)
        self.assertEqual(kinds, ['up', 'scp', 'down'])
        self.assertIn('scp failed', str(error))

    def test_wifi_that_was_already_on_is_not_turned_off(self):
        kinds, *_ = self.go(up={'addresses': ['192.168.1.9'], 'borrowed': False})
        self.assertEqual(kinds, ['up', 'scp'])

    def test_public_address_is_refused(self):
        kinds, _, _, error = self.go(up={'addresses': ['8.8.8.8'], 'borrowed': True})
        self.assertEqual(kinds, ['up', 'down'])
        self.assertIn('no local address', str(error))

    def test_unconfirmed_settle_is_reported(self):
        _, _, said, error = self.go(down={'error': 'gone'})
        self.assertIsNone(error)
        self.assertIn('its timer ends', said[-1])

    def test_passphrase_never_appears_in_arguments(self):
        _, calls, said, _ = self.go(secret='hunter2-hunter2')
        self.assertEqual(calls[0][1]['input'], 'hunter2-hunter2\n')
        self.assertNotIn('hunter2', repr([a for a, _ in calls]) + repr(said))


if __name__ == '__main__':
    unittest.main()

"""Failure-path checks: corrupt transfers and BLE loss must not leave an AP."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

SOURCE = Path(__file__).resolve().parents[2] / 'network-rootfs/usr/local/sbin/krotoa-adelaine'
loader = importlib.machinery.SourceFileLoader('photo_request', str(SOURCE))
spec = importlib.util.spec_from_loader(loader.name, loader)
module = importlib.util.module_from_spec(spec)
loader.exec_module(module)


class PhotoRequestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / 'radio.json'
        self.store = Path(self.tmp.name) / 'photos'
        for name, value in [('STATE', self.state), ('STORE', self.store)]:
            p = patch.object(module, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.config = {'bluetooth_address': 'B8:27:EB:0B:38:78', 'home_host': '10.0.0.241', 'hotspot_host': '10.42.0.199'}

    def test_ble_return_failure_still_disables_ap(self):
        self.state.write_text(json.dumps({'visit': True, 'ap': True, 'token': '0123456789abcdef', 'wifi': 'disabled'}))
        with patch.object(module, 'ssh', side_effect=OSError('unreachable')), patch.object(module, 'Bluetooth') as ble, patch.object(module, 'run') as run, patch.object(module, 'text', return_value=''):
            ble.return_value.process = None
            ble.return_value.open.side_effect = TimeoutError('Pi powered off')
            with self.assertRaisesRegex(RuntimeError, 'Pi powered off'):
                module.cleanup(self.config)
            calls = [c.args for c in run.call_args_list]
            self.assertIn(('nmcli', '--wait', '15', 'connection', 'down', module.AP), calls)
            self.assertIn(('nmcli', 'radio', 'wifi', 'off'), calls)
            self.assertFalse(self.state.exists())

    def test_cleanup_never_claims_success_with_ap_still_up(self):
        self.state.write_text(json.dumps({'ap': True}))
        with patch.object(module, 'run', return_value=Mock(stderr=b'busy')), patch.object(module, 'text', return_value=module.AP):
            with self.assertRaisesRegex(RuntimeError, 'STILL ACTIVE'):
                module.cleanup(self.config)
            self.assertTrue(self.state.exists())

    def test_return_uses_working_ssh_without_reopening_bluetooth(self):
        self.state.write_text(json.dumps({'visit': True, 'ap': True, 'token': '01234567', 'wifi': 'disabled'}))
        with patch.object(module, 'ssh', return_value=b'ok returning 01234567\n') as ssh, patch.object(module, 'Bluetooth') as ble, patch.object(module, 'run'), patch.object(module, 'text', return_value=''):
            module.cleanup(self.config)
            ssh.assert_called_once_with(self.config, '10.42.0.199', 'return 01234567')
            ble.return_value.open.assert_not_called()
            ble.return_value.command.assert_not_called()
            self.assertFalse(self.state.exists())

    def test_bad_transfer_does_not_replace_existing_latest(self):
        self.store.mkdir()
        latest = self.store / 'latest.json'
        latest.write_text('{"id":"12"}')
        with patch.object(module, 'ssh', return_value=b'bad'):
            with self.assertRaises(ValueError):
                module.fetch({}, 'unused', {'id': '13', 'bytes': 9, 'sha256': 'a' * 64})
        self.assertEqual(json.loads(latest.read_text()), {'id': '12'})
        self.assertFalse((self.store / '13.jpg').exists())

    def test_lan_path_does_not_open_radios(self):
        info = {'id': '1', 'bytes': 4, 'sha256': 'a' * 64}
        with patch.object(module, 'ssh', return_value=json.dumps(info)), patch.object(module, 'fetch') as fetch, patch.object(module, 'Bluetooth') as ble, patch.object(module, 'run') as run:
            module.request(self.config)
            fetch.assert_called_once()
            ble.assert_not_called()
            run.assert_not_called()

    def test_invalid_metadata_is_rejected(self):
        for info in [{'id': '../key'}, {'id': '1', 'bytes': 999999999, 'sha256': 'a'*64}]:
            with self.assertRaises(ValueError):
                module.metadata(json.dumps(info))


if __name__ == '__main__':
    unittest.main()

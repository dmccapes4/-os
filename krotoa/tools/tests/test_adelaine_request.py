"""The legacy phone request entrypoint now uses blessh without leasing Wi-Fi."""
import hashlib
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'fleet/blessh'))
loader = importlib.machinery.SourceFileLoader('photo_request', str(ROOT / 'krotoa/network-rootfs/usr/local/sbin/krotoa-adelaine'))
spec = importlib.util.spec_from_loader(loader.name, loader)
module = importlib.util.module_from_spec(spec);loader.exec_module(module)

class PhotoRequestTests(unittest.TestCase):
    def test_ble_failure_retains_previous_latest_receipt(self):
        with tempfile.TemporaryDirectory() as d, patch.object(module, 'STORE', Path(d)):
            previous = Path(d) / 'latest.json';previous.write_text('{"id":"6"}')
            camera = Mock();camera.info.return_value={'id':'7'}
            camera.retrieve.side_effect=ConnectionError('BLE lost')
            with self.assertRaises(ConnectionError):module.request({}, camera)
            self.assertEqual(json.loads(previous.read_text()), {'id':'6'})
            camera.capture.assert_not_called()

    def test_success_publishes_only_verified_image(self):
        with tempfile.TemporaryDirectory() as d, patch.object(module, 'STORE', Path(d)):
            data=b'photo';path=Path(d)/'7.jpg';path.write_bytes(data)
            camera=Mock();camera.info.return_value={'id':'7','bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
            camera.retrieve.return_value=path
            module.request({}, camera)
            self.assertEqual(json.loads((Path(d)/'status.json').read_text())['state'],'complete')
            camera.retrieve.assert_called_once_with('7', path)

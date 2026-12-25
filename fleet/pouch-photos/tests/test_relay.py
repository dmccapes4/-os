import hashlib
import importlib.util
from importlib.machinery import SourceFileLoader
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, MagicMock

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'krotoa/photo_service'))
source = Path(__file__).resolve().parents[1] / 'pouch-photos'
spec = importlib.util.spec_from_loader('pouch_relay', SourceFileLoader('pouch_relay', str(source)))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        token = self.root / 'token'
        token.write_text('x' * 64)
        self.camera = Mock()
        self.relay = module.Relay({'url': 'https://example.com', 'token_file': str(token),
                                  'camera_peer': 'adelaine'}, self.root, self.camera)

    def job(self, action):
        return self.relay.accept({'id': 'a' * 32, 'action': action, 'expires_at': time.time() + 600})

    def response(self, value):
        return io.BytesIO(json.dumps(value).encode())

    def test_upload_retry_reuses_captured_photo_without_camera_visit(self):
        data = b'verified JPEG bytes'
        digest = hashlib.sha256(data).hexdigest()
        self.camera.capture.return_value = '7'
        def retrieve(ident, path, thumbnail):
            self.assertEqual(ident, '7')
            Path(path).write_bytes(data)
            return Path(path)
        self.camera.retrieve.side_effect = retrieve
        job = self.job('capture')
        self.relay.http = Mock(side_effect=OSError('network down after retrieval'))
        with self.assertRaises(OSError):
            self.relay.deliver(job)
        recovered = json.loads(self.relay.pending.read_text())
        self.assertEqual(recovered['phase'], 'retrieved')
        recovered['resuming'] = True
        self.relay.http = Mock(side_effect=[self.response({'id': digest, 'sha256': digest}),
                                           self.response({'state': 'complete'})])
        self.relay.deliver(recovered)
        self.camera.capture.assert_called_once_with()
        self.assertFalse(self.relay.pending.exists())

    def test_unknown_capture_after_restart_never_replays_camera_write(self):
        job = self.job('capture')
        job['resuming'] = True
        self.relay.http = Mock(return_value=self.response({'state': 'failed'}))
        self.relay.deliver(job)
        self.camera.capture.assert_not_called()
        self.assertIn('capture was not repeated', job['result']['error'])

    def test_confirmed_capture_can_resume_download_without_new_capture(self):
        job = self.job('capture')
        job.update(phase='captured', image_id='7', resuming=True)
        self.camera.retrieve.side_effect = ConnectionError('download failed')
        self.relay.http = Mock(return_value=self.response({'state': 'failed'}))
        self.relay.deliver(job)
        self.camera.capture.assert_not_called()
        self.assertEqual(self.camera.retrieve.call_args.args[0], '7')

    def test_catalog_returns_ids_without_uploading_image(self):
        self.camera.catalog.return_value = {'ids': ['7', '6'], 'more': False}
        self.relay.http = Mock(return_value=self.response({'state': 'complete'}))
        job = self.job('list')
        self.relay.deliver(job)
        self.camera.retrieve.assert_not_called()
        self.assertEqual(self.relay.http.call_count, 1)
        self.assertIn('/result', self.relay.http.call_args.args[0])
        self.assertEqual(job['result']['catalog']['ids'], ['7', '6'])

    def test_changed_saved_photo_is_not_uploaded(self):
        path = self.root / 'changed.jpg'
        path.write_bytes(b'changed')
        job = {'id': 'a' * 32, 'phase': 'retrieved', 'path': str(path), 'sha256': '0' * 64}
        self.relay.http = Mock()
        with self.assertRaisesRegex(ValueError, 'checksum changed'):
            self.relay.deliver(job)
        self.relay.http.assert_not_called()

    def test_expired_request_does_not_touch_camera(self):
        with self.assertRaisesRegex(ValueError, 'expired'):
            self.relay.accept({'id': 'a' * 32, 'action': 'capture', 'expires_at': 1})
        self.camera.capture.assert_not_called()
        self.assertFalse(self.relay.pending.exists())

    def test_bad_remote_schema_never_touches_camera_or_pending_file(self):
        for value in (None, [], {'id': 123}, {'id': 'a' * 32, 'expires_at': 'tomorrow'},
                      {'id': 'a' * 32, 'expires_at': float('nan')},
                      {'id': 'a' * 32, 'expires_at': float('inf')}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.relay.accept(value)
        self.assertFalse(self.relay.pending.exists())
        self.camera.capture.assert_not_called()

    def test_oversized_api_response_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Oversized'):
            self.relay.response(io.BytesIO(b'x' * 65537))

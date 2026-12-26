import contextlib
import fcntl
import hashlib
import importlib.machinery
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
loader = importlib.machinery.SourceFileLoader('fleet_camera_test', str(HERE / 'fleet-camera'))
spec = importlib.util.spec_from_loader(loader.name, loader)
camera = importlib.util.module_from_spec(spec); loader.exec_module(camera)


class CameraCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'images').mkdir()
        self.data = bytes(range(256)) * 200
        (self.root / 'images/7.jpg').write_bytes(self.data)
        (self.root / 'latest_id').write_text('7')
        for obj, attr, value in ((camera, 'RUN', self.root), (camera.store, 'ROOT', self.root)):
            p = patch.object(obj, attr, value); p.start(); self.addCleanup(p.stop)

    def test_info_and_export_roundtrip_exactly_one_pinned_image(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            camera.main(['info'])
        metadata = json.loads(out.getvalue())
        self.assertEqual(metadata, {'id':'7','bytes':len(self.data),'sha256':hashlib.sha256(self.data).hexdigest()})
        binary = io.BytesIO()
        with patch.object(camera.sys, 'stdout', types.SimpleNamespace(buffer=binary)):
            camera.main(['export', '7'])
        self.assertEqual(binary.getvalue(), self.data)

    def test_catalog_does_not_export_or_capture(self):
        (self.root / 'images/8.jpg').write_bytes(b'next')
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(camera.store, 'capture') as capture:
            camera.main(['list', '--before', '8'])
        self.assertEqual(json.loads(out.getvalue()), {'ids':['7'],'more':False})
        capture.assert_not_called()

    def test_second_capture_fails_before_native_camera_is_called(self):
        with (self.root / 'fleet-camera-capture.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with patch.object(camera.store, 'capture') as capture, self.assertRaisesRegex(ValueError, 'busy'):
                camera.main(['capture'])
            capture.assert_not_called()

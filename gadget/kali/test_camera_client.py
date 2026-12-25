"""The handheld uses the common blessh camera client; verify its integration."""
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'fleet/blessh'))
import fleet_ssh

class HandheldCameraTests(unittest.TestCase):
    def test_capture_cli_never_recaptures_after_retrieval_failure(self):
        with patch.object(fleet_ssh, 'Camera') as factory:
            camera = factory.return_value
            camera.capture.return_value = '7'
            camera.retrieve.side_effect = ConnectionError('link lost')
            with self.assertRaises(ConnectionError):
                fleet_ssh.photo_main(['capture', '--thumbnail'])
            camera.capture.assert_called_once_with()
            camera.retrieve.assert_called_once_with('7', None, True)

    def test_thumbnail_cli_preserves_explicit_image_id(self):
        with patch.object(fleet_ssh, 'Camera') as factory, patch('builtins.print'):
            fleet_ssh.photo_main(['thumbnail', '--id', '7', '--output', '/tmp/preview.jpg'])
            factory.return_value.capture.assert_not_called()
            factory.return_value.retrieve.assert_called_once_with('7', '/tmp/preview.jpg', True)

import importlib.util
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

source=Path(__file__).resolve().parents[1]/'ble-status/camera_commands.py'
spec=importlib.util.spec_from_file_location('camera_commands',source)
camera=importlib.util.module_from_spec(spec);spec.loader.exec_module(camera)


class CameraCommands(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);(self.root/'images').mkdir()
        (self.root/'latest_id').write_text('1\n');(self.root/'images/1.jpg').write_bytes(b'jpeg bytes')
        self.patch=patch.object(camera,'ROOT',self.root);self.patch.start();self.addCleanup(self.patch.stop)

    def test_latest_id_is_pinned_and_chunks_match(self):
        self.assertTrue(camera.handle_command('image-info').startswith('ok image-info id=1 bytes=10 sha256='))
        (self.root/'latest_id').write_text('2\n')
        self.assertIn('id=1 offset=0 eof=1',camera.handle_command('image-chunk 1 0 240'))

    def test_status_does_not_require_network_commands(self):
        with patch.object(camera.subprocess,'run',side_effect=AssertionError('status must not query the network')):
            self.assertIn('transport=ble mode=camera',camera.handle_command('status'))

    def test_invalid_requests_never_execute_commands(self):
        with patch.object(camera.subprocess,'run') as run:
            for text in ('hotspot','wifi-stop','reboot','capture; reboot','image-info ../secret','image-chunk 1 0 0','image-chunk 1 0 241','image-chunk 1 99'):
                self.assertTrue(camera.handle_command(text).startswith('err'),text)
            run.assert_not_called()

    def test_symlink_is_not_exported(self):
        (self.root/'images/2.jpg').symlink_to(self.root/'latest_id')
        self.assertTrue(camera.handle_command('image-info 2').startswith('err'))

    def test_capture_cannot_report_an_old_image_as_success(self):
        with patch.object(camera.subprocess,'run',return_value=subprocess.CompletedProcess([],0,str(self.root/'images/1.jpg')+'\n','')):
            self.assertIn('without publishing a new image',camera.handle_command('capture'))

    def test_capture_uses_the_worker_image_when_latest_advances(self):
        def capture(*args,**kwargs):
            (self.root/'images/2.jpg').write_bytes(b'captured')
            (self.root/'images/3.jpg').write_bytes(b'scheduled')
            (self.root/'latest_id').write_text('3\n')
            return subprocess.CompletedProcess([],0,str(self.root/'images/2.jpg')+'\n','')
        with patch.object(camera.subprocess,'run',side_effect=capture):
            self.assertEqual(camera.handle_command('capture'),'ok capture id=2')

    def test_capture_failure_is_visible_and_not_replayed(self):
        with patch.object(camera.subprocess,'run',return_value=subprocess.CompletedProcess([],1,'','camera absent')) as run:
            self.assertEqual(camera.handle_command('capture'),'err capture camera absent')
            run.assert_called_once()

    def test_frame_timeout_is_readable_and_full_detail_is_logged(self):
        detail = "err Command '['ffmpeg', '-i', '/dev/video0', 'many arguments']' timed out after 20 seconds"
        with patch.object(camera.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, '', detail)) as run, self.assertLogs(camera.LOG, 'WARNING') as logs:
            self.assertEqual(camera.handle_command('capture'),
                             'err capture camera frame timed out after 20s; no new image confirmed')
        self.assertIn(detail, logs.output[0])
        run.assert_called_once()

    def test_utility_timeout_is_unknown_and_never_replayed(self):
        with patch.object(camera.subprocess, 'run', side_effect=subprocess.TimeoutExpired('capture', 50)) as run, self.assertLogs(camera.LOG, 'WARNING'):
            self.assertEqual(camera.handle_command('capture'),
                             'err capture result unknown: capture utility timed out; capture was not repeated')
        run.assert_called_once()

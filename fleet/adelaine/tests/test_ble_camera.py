import importlib.util
import subprocess
import base64
import hashlib
import json
import shutil
from pathlib import Path
import tempfile
import threading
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

    def test_status_distinguishes_boot_identity_from_usb_video_interfaces(self):
        proc = self.root / 'proc'
        (proc / 'sys/kernel/random').mkdir(parents=True)
        boot = 'c2ded85b-33d1-4203-928a-1643e885e46c'
        (proc / 'sys/kernel/random/boot_id').write_text(boot)
        (proc / 'uptime').write_text('42.89 20.00\n')
        usb = self.root / 'usb'
        for name, kind in [('1-1:1.0', '0e'), ('1-1:1.1', '0e'), ('1-1:1.4', '08')]:
            (usb / name).mkdir(parents=True)
            (usb / name / 'bInterfaceClass').write_text(kind)
        with patch.object(camera, 'PROC', proc), patch.object(camera, 'USB', usb), patch.object(camera.subprocess, 'run') as run:
            reply = camera.handle_command('status')
            self.assertIn('boot=' + boot, reply)
            self.assertIn('uptime_s=42 usb_video_interfaces=2', reply)
            self.assertLessEqual(len(reply.encode()), 480)
            run.assert_not_called()
            (usb / '1-1:1.0/bInterfaceClass').unlink()
            (usb / '1-1:1.1/bInterfaceClass').unlink()
            self.assertIn('boot=' + boot, camera.handle_command('status'))
            self.assertIn('usb_video_interfaces=0', camera.handle_command('status'))

    def test_missing_diagnostics_do_not_break_status(self):
        with patch.object(camera, 'PROC', self.root / 'missing-proc'), patch.object(camera, 'USB', self.root / 'missing-usb'):
            self.assertIn('boot=unknown uptime_s=unknown usb_video_interfaces=0', camera.handle_command('status'))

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

    def test_concurrent_capture_is_refused_while_stored_reads_still_work(self):
        started, release = threading.Event(), threading.Event()
        replies = []
        def execute(*args, **kwargs):
            started.set()
            if not release.wait(2):
                raise TimeoutError('test capture was not released')
            return subprocess.CompletedProcess([], 1, '', 'camera absent')
        with patch.object(camera.subprocess, 'run', side_effect=execute) as run:
            worker = threading.Thread(target=lambda: replies.append(camera.handle_command('capture')))
            worker.start()
            try:
                self.assertTrue(started.wait(2))
                self.assertIn('capture busy', camera.handle_command('capture'))
                self.assertIn('id=1 offset=0 eof=1', camera.handle_command('image-chunk 1 0'))
                self.assertTrue(camera.handle_command('image-info 1').startswith('ok image-info'))
            finally:
                release.set()
                worker.join(3)
            self.assertFalse(worker.is_alive())
            run.assert_called_once()
        self.assertEqual(replies, ['err capture camera absent'])
        self.assertFalse(camera.CAPTURE_LOCK.locked())

    def test_thumbnail_generation_busy_does_not_start_another_encoder(self):
        with camera.THUMBNAIL_LOCK, patch.object(camera.subprocess, 'run') as run:
            self.assertIn('thumbnail generation busy', camera.handle_command('thumbnail-info 1'))
            run.assert_not_called()
        self.assertFalse(camera.THUMBNAIL_LOCK.locked())

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg tools required')
    def test_thumbnail_is_small_cached_and_pinned_while_latest_changes(self):
        original = self.root / 'images/1.jpg'
        subprocess.run(['ffmpeg', '-nostdin', '-y', '-v', 'error', '-f', 'lavfi',
                        '-i', 'testsrc2=size=1280x720:rate=1', '-frames:v', '1',
                        '-threads', '1', '-q:v', '3', str(original)], check=True, timeout=10)
        before = original.read_bytes()
        info = camera.handle_command('thumbnail-info')
        thumbnail = self.root / 'thumbnails/1.jpg'
        data = thumbnail.read_bytes()
        self.assertEqual(info, f'ok thumbnail-info id=1 bytes={len(data)} sha256={hashlib.sha256(data).hexdigest()}')
        self.assertLess(len(data), len(before))
        probe = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries',
                                         'stream=width,height', '-of', 'json', str(thumbnail)], timeout=5)
        dimensions = json.loads(probe)['streams'][0]
        self.assertEqual((dimensions['width'], dimensions['height']), (320, 180))
        (self.root / 'latest_id').write_text('2\n')
        with patch.object(camera.subprocess, 'run', side_effect=AssertionError('cached thumbnail must not regenerate')):
            self.assertEqual(camera.handle_command('thumbnail-info 1'), info)
            reply = camera.handle_command('thumbnail-chunk 1 0 240')
            self.assertTrue(reply.startswith('ok thumbnail-chunk id=1 offset=0 eof=0 data='))
            self.assertEqual(base64.b64decode(reply.split('data=')[1]), data[:240])
        self.assertEqual(original.read_bytes(), before)
        self.assertEqual(list(thumbnail.parent.glob('.*')), [])

    def test_thumbnail_failure_does_not_publish_partial_cache(self):
        with patch.object(camera.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, '', 'invalid JPEG')):
            self.assertIn('thumbnail generation failed: invalid JPEG', camera.handle_command('thumbnail-info 1'))
        self.assertFalse((self.root / 'thumbnails/1.jpg').exists())
        self.assertEqual(list((self.root / 'thumbnails').iterdir()), [])

    def test_thumbnail_cache_symlink_is_refused(self):
        (self.root / 'thumbnails').mkdir()
        (self.root / 'thumbnails/1.jpg').symlink_to(self.root / 'latest_id')
        self.assertIn('thumbnail must be a stored file', camera.handle_command('thumbnail-info 1'))

    def test_catalog_pages_ids_without_reading_or_transcoding_photos(self):
        for ident in range(2, 21):
            (self.root / 'images' / f'{ident}.jpg').write_bytes(b'photo')
        (self.root / 'images/21.jpg').write_bytes(b'')
        (self.root / 'images/22.jpg').symlink_to(self.root / 'latest_id')
        with patch.object(camera.subprocess, 'run', side_effect=AssertionError('listing must not transcode')):
            first = camera.handle_command('image-list')
            self.assertEqual(first, 'ok image-list ids=' + ','.join(map(str, range(20, 4, -1))) + ' more=1')
            self.assertEqual(camera.handle_command('image-list 5'), 'ok image-list ids=4,3,2,1 more=0')
            self.assertEqual(camera.handle_command('image-list 1'), 'ok image-list ids= more=0')

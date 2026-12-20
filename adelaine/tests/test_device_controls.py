import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1] / 'bin'


def load(name):
    loader = importlib.machinery.SourceFileLoader(name, str(ROOT / name))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


control = load('adelaine-device')
worker = load('adelaine-camera-worker')


class DeviceTests(unittest.TestCase):
    def test_interval_rejects_invalid_or_injected_values(self):
        for value in ['0', '-1', '0.5', '3601', '1;reboot', '1\n2']:
            with self.assertRaises(ValueError):
                control.interval(value)
        self.assertEqual(control.interval('1'), 1)
        self.assertEqual(control.interval('3600'), 3600)

    def test_setting_preserves_unrelated_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            conf = Path(directory) / 'adelaine.conf'
            conf.write_text('# user settings\ncamera_led=on\ncapture_interval=60\n')
            with patch.object(control, 'CONF', conf):
                control.setting('capture_interval', 1)
                self.assertEqual(control.camera_interval(), 1)
            self.assertIn('camera_led=on', conf.read_text())
            self.assertEqual(conf.read_text().count('capture_interval='), 1)

    def test_interval_change_does_not_start_stopped_camera(self):
        with tempfile.TemporaryDirectory() as directory:
            lock = open(Path(directory) / 'lock', 'w')
            with patch('builtins.open', return_value=lock), patch.object(control, 'setting'), patch.object(control, 'active', return_value=False), patch.object(control, 'run') as run:
                control.main(['camera-interval', '5'])
                run.assert_not_called()

    def test_camera_stop_disables_path_before_stopping_worker(self):
        with tempfile.TemporaryDirectory() as directory:
            lock = open(Path(directory) / 'lock', 'w')
            with patch('builtins.open', return_value=lock), patch.object(control, 'run') as run:
                control.main(['camera-stop'])
            self.assertEqual(run.call_args_list[0].args, ('systemctl', 'disable', '--now', 'adelaine-camera.path'))
            self.assertIn(control.CAMERA, run.call_args_list[1].args)

    def test_manual_capture_restores_schedule_after_camera_failure(self):
        error = control.subprocess.CalledProcessError(1, 'adelaine-camera-worker')
        with (patch.object(control, 'active', return_value=True),
              patch.object(control, 'run', side_effect=[Mock(), Mock(), error, Mock()]) as run):
            with self.assertRaises(control.subprocess.CalledProcessError):
                control.capture_once()
        self.assertEqual(run.call_args_list[1].args,
                         ('systemctl', 'stop', control.CAMERA_PATH, control.CAMERA))
        self.assertEqual(run.call_args_list[-1].args, ('systemctl', 'start', control.CAMERA_PATH))

    def test_backlight_failure_clears_cooperative_pause(self):
        import subprocess
        def execute(*args, **kwargs):
            if args[0] == 'pinctrl':
                raise subprocess.CalledProcessError(1, args)
            return Mock(returncode=0)
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / 'screen-off'
            with patch.object(control, 'SCREEN_OFF', marker), patch.object(Path, 'read_text', return_value='240,280'), patch.object(control, 'active', return_value=True), patch.object(control, 'panel_power') as power, patch.object(control, 'run', side_effect=execute):
                with self.assertRaises(subprocess.CalledProcessError):
                    control.screen(False)
            self.assertFalse(marker.exists())
            power.assert_called_with(True)

    def test_panel_power_sends_sleep_and_wake_in_order(self):
        with patch.object(Path, 'read_text', return_value='panel-mipi-dbi dev=spi0.0'), patch.object(Path, 'write_text') as write, patch.object(control.time, 'sleep') as sleep:
            control.panel_power(False)
            control.panel_power(True)
        self.assertEqual([call.args[0] for call in write.call_args_list], ['28\n', '10\n', '11\n', '29\n'])
        self.assertEqual(sleep.call_count, 2)

    def test_publish_ignores_partial_and_advances_completed_id(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            stage = base / '.frames'; stage.mkdir()
            (base / 'images').mkdir()
            (stage / '000000000014.jpg').write_bytes(b'completed')
            (stage / '000000000015.jpg.tmp').write_bytes(b'partial')
            with patch.object(worker, 'BASE', base):
                worker.publish(stage)
            self.assertEqual((base / 'latest_id').read_text().strip(), '14')
            self.assertEqual((base / 'next_id').read_text().strip(), '15')
            self.assertEqual((base / 'latest.jpg').read_bytes(), b'completed')
            self.assertTrue((stage / '000000000015.jpg.tmp').exists())
            self.assertFalse((base / 'images/15.jpg').exists())

    def test_existing_photo_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory); stage = base / '.frames'; stage.mkdir()
            (base / 'images').mkdir()
            (base / 'images/2.jpg').write_bytes(b'original')
            (stage / '000000000002.jpg').write_bytes(b'replacement')
            with patch.object(worker, 'BASE', base), self.assertRaises(RuntimeError):
                worker.publish(stage)
            self.assertEqual((base / 'images/2.jpg').read_bytes(), b'original')

    def test_recovery_skips_empty_staged_photo(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            stage = base / '.frames'
            stage.mkdir()
            (base / 'images').mkdir()
            (stage / '000000000009.jpg').touch()
            with patch.object(worker, 'BASE', base):
                worker.publish(stage, recover=True)
            self.assertFalse((base / 'latest.jpg').exists())
            self.assertFalse((base / 'next_id').exists())
            self.assertEqual(list((base / 'images').iterdir()), [])


if __name__ == '__main__':
    unittest.main()

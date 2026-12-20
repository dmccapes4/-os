import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('record', Path(__file__).parents[1] / 'tools/record.py')
record = importlib.util.module_from_spec(spec)
spec.loader.exec_module(record)
RUN = '20261208T200000Z-123456abcdef'


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ('clips', 'spool', 'interrupted'):
            (self.root / name).mkdir()
        self.config = {'max_bytes': 150, 'reserve_bytes': 100, 'headroom_bytes': 20}

    def clip(self, n, size=80):
        p = self.root / 'clips' / f'{RUN}-clip-{n:06d}.mkv'
        p.write_bytes(b'x' * size)
        os.utime(p, ns=(n + 1, n + 1))
        return p

    def test_budget_removes_oldest_and_preserves_other_files(self):
        first, second = self.clip(0), self.clip(1)
        unrelated = self.root / 'clips' / 'family-video.mkv'
        unrelated.write_bytes(b'private unrelated footage')
        result = record.prune(self.root, self.config, lambda: 1000)
        self.assertFalse(first.exists())
        self.assertTrue(second.exists())
        self.assertTrue(unrelated.exists())
        self.assertEqual(result['deleted_clips'], 1)

    def test_free_space_pressure_also_triggers_deletion(self):
        p = self.clip(0, 10)
        record.prune(self.root, self.config, lambda: 90 if p.exists() else 200)
        self.assertFalse(p.exists())

    def test_no_deletion_of_active_segment_or_symlink_target(self):
        run = self.root / 'spool' / RUN
        run.mkdir()
        current = run / 'clip-000001.mkv'
        current.write_bytes(b'x' * 200)
        target = self.root / 'external.mkv'
        target.write_bytes(b'keep')
        (self.root / 'clips' / f'{RUN}-clip-000000.mkv').symlink_to(target)
        with self.assertRaises(RuntimeError):
            record.prune(self.root, self.config, lambda: 1000)
        self.assertEqual(target.read_bytes(), b'keep')
        self.assertTrue(current.exists())

    def test_publish_only_closed_csv_entries_and_recover_crash_tail(self):
        run = self.root / 'spool' / RUN
        run.mkdir()
        (run / 'clip-000000.mkv').write_bytes(b'closed')
        (run / 'clip-000001.mkv').write_bytes(b'open')
        (run / 'closed.csv').write_text('clip-000000.mkv,0,60\nclip-000001.mkv,60,')
        self.assertEqual(record.publish(self.root, run), 1)
        self.assertEqual(record.publish(self.root, run), 0)
        self.assertTrue((run / 'clip-000001.mkv').exists())
        record.recover(self.root)
        self.assertEqual((self.root / 'clips' / f'{RUN}-clip-000000.mkv').read_bytes(), b'closed')
        self.assertEqual((self.root / 'interrupted' / f'{RUN}-clip-000001.mkv').read_bytes(), b'open')
        self.assertFalse(run.exists())

    def test_low_disk_without_managed_clips_stops_without_deleting_unrelated(self):
        p = self.root / 'unrelated.data'
        p.write_text('keep')
        with self.assertRaises(RuntimeError):
            record.prune(self.root, self.config, lambda: 0)
        self.assertEqual(p.read_text(), 'keep')


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.detector = record.MotionDetector({'motion_pixel_delta': 20,
            'motion_changed_fraction': 0.03, 'motion_confirm_frames': 2,
            'motion_quiet_seconds': 10}, lambda *event: self.events.append(event))

    def test_constant_scene_and_uniform_brightness_change_do_not_trigger(self):
        for i, value in enumerate([30, 30, 80, 90, 90, 50]):
            self.detector.update(bytes([value] * 100), i)
        self.assertEqual(self.events, [])

    def test_moving_object_opens_and_closes_event(self):
        self.detector.update(bytes([30] * 100), 0)
        first = bytes([180] * 20 + [30] * 80)
        second = bytes([30] * 20 + [180] * 20 + [30] * 60)
        self.detector.update(first, 0.2)
        self.assertEqual(self.events, [])
        self.detector.update(second, 0.4)
        self.assertTrue(self.detector.active)
        self.detector.update(second, 11)
        self.assertEqual([e[0] for e in self.events], ['motion_start', 'motion_end'])
        self.assertFalse(self.detector.active)


if __name__ == '__main__':
    unittest.main()

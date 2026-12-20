import importlib.util
from importlib.machinery import SourceFileLoader
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import unittest

path=Path(__file__).resolve().parents[1]/'bin/adelaine-camera-worker'
spec=importlib.util.spec_from_loader('schedule_worker',SourceFileLoader('schedule_worker',str(path)))
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)

class CaptureSchedule(unittest.TestCase):
    def test_pacific_boundaries(self):
        zone=ZoneInfo('America/Los_Angeles')
        for hour,minute,expected in [(21,59,False),(22,0,True),(23,59,True),(0,0,True),(5,59,True),(6,0,False)]:
            with self.subTest(hour=hour,minute=minute):
                self.assertEqual(worker.is_night(datetime(2026,12,15,hour,minute,tzinfo=zone)),expected)

    def test_next_hour_and_daylight_saving_repeated_hour(self):
        zone=ZoneInfo('America/Los_Angeles')
        for fold in (0,1):
            now=datetime(2026,11,1,1,30,tzinfo=zone,fold=fold)
            self.assertEqual(worker.night_wait(now),1800)
        first=datetime(2026,11,1,1,0,tzinfo=zone,fold=0)
        second=datetime(2026,11,1,1,0,tzinfo=zone,fold=1)
        self.assertNotEqual(int(first.timestamp())//3600,int(second.timestamp())//3600)

    def test_night_stream_is_limited_to_one_warmed_frame(self):
        command=worker.capture_command('/dev/video0',640,480,Path('/tmp/frames'),4,1,once=True)
        self.assertEqual(command[command.index('-frames:v')+1],'1')
        self.assertNotIn('fps=1/3600',' '.join(command))
        self.assertIn(r'select=gte(n\,29)',command)

    def test_ten_minute_slots_and_morning_boundary(self):
        zone = ZoneInfo('America/Los_Angeles')
        for hour, minute in [(22, 0), (1, 20), (5, 50)]:
            with self.subTest(hour=hour, minute=minute):
                now = datetime(2026, 12, 15, hour, minute, tzinfo=zone)
                self.assertEqual(worker.night_wait(now, 600), 600)
        before_morning = datetime(2026, 12, 15, 5, 59, 59, tzinfo=zone)
        self.assertEqual(worker.night_wait(before_morning, 600), 1)

if __name__=='__main__':unittest.main()

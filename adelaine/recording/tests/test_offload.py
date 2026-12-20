import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('offload', Path(__file__).parents[1] / 'tools/offload.py')
offload = importlib.util.module_from_spec(spec)
spec.loader.exec_module(offload)
NAME = '20261208T200000Z-123456abcdef-clip-000000.mkv'


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = b'completed camera footage' * 100
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.dest = self.root / NAME
        self.config = {'mount': str(self.root), 'destination': str(self.root / 'videos'),
                       'volume_uuid': 'expected-uuid', 'host': 'adelaine',
                       'remote_directory': '/var/lib/adelaine-camera/clips', 'reserve_bytes': 1}

    def test_wrong_disk_and_readonly_mount_refuse_without_creating_directory(self):
        for uuid, options in [('root-filesystem', 'rw'), ('expected-uuid', 'ro')]:
            info = {'filesystems': [{'uuid': uuid, 'target': str(self.root), 'options': options}]}
            with patch.object(offload.subprocess, 'check_output', return_value=json.dumps(info)):
                with self.assertRaises(RuntimeError):
                    offload.check_volume(self.config)
            self.assertFalse((self.root / 'videos').exists())

    def test_resume_verified_then_skip_without_second_download(self):
        partial = self.dest.with_suffix('.mkv.part')
        partial.write_bytes(self.data[:40])
        def transfer(*args, **kwargs):
            self.assertTrue(kwargs['input'].startswith('reget '))
            with partial.open('ab') as stream:
                stream.write(self.data[40:])
        with patch.object(offload, 'remote_hash', return_value=self.sha), \
             patch.object(offload.subprocess, 'run', side_effect=transfer) as download:
            self.assertTrue(offload.copy_clip(self.config, self.dest, NAME, len(self.data), 1234.0))
            self.assertFalse(offload.copy_clip(self.config, self.dest, NAME, len(self.data), 1234.0))
            self.assertEqual(download.call_count, 1)
        self.assertEqual(self.dest.read_bytes(), self.data)
        self.assertFalse(partial.exists())
        self.assertEqual(json.loads(self.dest.with_suffix('.mkv.json').read_text())['sha256'], self.sha)

    def test_checksum_failure_never_publishes(self):
        partial = self.dest.with_suffix('.mkv.part')
        def corrupt(*args, **kwargs):
            partial.write_bytes(b'corrupt')
        with patch.object(offload, 'remote_hash', return_value=self.sha), \
             patch.object(offload.subprocess, 'run', side_effect=corrupt):
            with self.assertRaises(RuntimeError):
                offload.copy_clip(self.config, self.dest, NAME, len(self.data), 1234.0)
        self.assertFalse(self.dest.exists())
        self.assertFalse(self.dest.with_suffix('.mkv.json').exists())

    def test_existing_archive_is_never_overwritten(self):
        self.dest.write_bytes(b'unrelated existing copy')
        with patch.object(offload, 'remote_hash', return_value=self.sha):
            with self.assertRaises(RuntimeError):
                offload.copy_clip(self.config, self.dest, NAME, len(self.data), 1234.0)
        self.assertEqual(self.dest.read_bytes(), b'unrelated existing copy')

    def test_manifest_ignores_unmanaged_names(self):
        rows = offload.manifest(f'{NAME}\t20\t1234.00\n../../other.mkv\t100\t1234\n')
        self.assertEqual(rows, [(1234.0, NAME, 20)])


if __name__ == '__main__':
    unittest.main()

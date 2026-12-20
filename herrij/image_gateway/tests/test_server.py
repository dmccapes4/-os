import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import Store, ThreadingHTTPServer, handler


class ImageGateway(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.mount = Path(self.temp.name) / 'backup'
        self.root = self.mount / 'images'
        self.mount.mkdir()
        self.root.mkdir()
        (self.mount / '.herrij-image-probe').write_text('ok')
        self.store = Store(self.root, 'test-uuid', self.mount)
        self.findmnt = {
            'filesystems': [{
                'uuid': 'test-uuid',
                'target': str(self.mount),
                'options': 'rw,relatime',
            }]
        }

    def tearDown(self):
        self.temp.cleanup()

    @patch('server.subprocess.check_output')
    def test_record_meta(self, check_output):
        check_output.return_value = json.dumps(self.findmnt)
        row = self.store.record_meta({'event': 'camera_removed', 'source': 'adelaine', 'level': 'warn'})
        self.assertEqual(row['event'], 'camera_removed')
        lines = (self.root / 'meta.jsonl').read_text().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])['source'], 'adelaine')

    @patch('server.display_image')
    @patch('server.subprocess.check_output')
    @patch('server.ffmpeg_jpeg', return_value=b'\xff\xd8\xff' + b'jpeg')
    def test_ingest_and_numago(self, _ffmpeg, check_output, _display):
        check_output.return_value = json.dumps(self.findmnt)
        first = self.store.ingest(b'raw-bytes-1')
        second = self.store.ingest(b'raw-bytes-2')
        self.assertEqual(first['numago'], 0)
        self.assertEqual(second['seq'], 2)
        latest = self.store.describe(0)
        prior = self.store.describe(1)
        self.assertEqual(latest['filename'], '000000000002.jpg')
        self.assertEqual(prior['filename'], '000000000001.jpg')
        path, content_type = self.store.open_image(1)
        self.assertEqual(content_type, 'image/jpeg')
        self.assertTrue(path.is_file())

    @patch('server.display_image')
    @patch('server.subprocess.check_output')
    @patch('server.ffmpeg_jpeg', return_value=b'\xff\xd8\xff' + b'jpeg')
    def test_http_routes(self, _ffmpeg, check_output, _display):
        check_output.return_value = json.dumps(self.findmnt)
        self.store.ingest(b'one')
        self.store.ingest(b'two')
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store, 'secret-token'))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        headers = {'Authorization': 'Bearer secret-token'}
        try:
            with urllib.request.urlopen(base + '/health') as resp:
                self.assertEqual(json.load(resp)['service'], 'herrij-image')
            req = urllib.request.Request(base + '/image', data=b'payload', method='POST', headers=headers)
            with urllib.request.urlopen(req) as resp:
                self.assertEqual(resp.status, 201)
            with urllib.request.urlopen(
                urllib.request.Request(base + '/view?numago=1', headers=headers)
            ) as resp:
                self.assertEqual(resp.headers['Content-Type'], 'image/jpeg')
            with urllib.request.urlopen(
                urllib.request.Request(base + '/image?numago=0', headers=headers)
            ) as resp:
                body = json.load(resp)
                self.assertEqual(body['numago'], 0)
                self.assertEqual(body['count'], 3)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    unittest.main()
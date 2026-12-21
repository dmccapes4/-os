import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import Store, ThreadingHTTPServer, handler
from requests_queue import photo_options


class PhotoRequests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(self.tmp.name)

    def test_requests_survive_restart_and_are_delivered_once(self):
        first = self.store.requests.create()
        self.assertEqual(first['id'], self.store.requests.create()['id'])
        restarted = Store(self.tmp.name)
        self.assertEqual(first['id'], restarted.requests.claim()['id'])
        self.assertIsNone(restarted.requests.claim())
        done = restarted.requests.finish(first['id'], {'state': 'failed', 'error': 'Pi not nearby'})
        self.assertEqual(done['state'], 'failed')
        self.assertNotEqual(first['id'], restarted.requests.create()['id'])

    def test_expired_request_does_not_run_later(self):
        first = self.store.requests.create()
        with patch('requests_queue.time.time', return_value=first['expires_at'] + 1):
            self.assertIsNone(self.store.requests.claim())
            self.assertEqual('failed', self.store.requests.read(first['id'])['state'])

    def test_pouch_queue_is_separate_and_validates_fixed_operations(self):
        legacy = self.store.requests.create()
        photo = self.store.pouch_requests.create({'action': 'thumbnail', 'image_id': '7'})
        self.assertEqual(photo['id'], self.store.pouch_requests.create({'action': 'thumbnail', 'image_id': '7'})['id'])
        listing = self.store.pouch_requests.create({'action': 'list', 'before': '7'})
        self.assertNotEqual(listing['id'], photo['id'])
        self.assertEqual(self.store.requests.claim()['id'], legacy['id'])
        self.assertEqual(self.store.pouch_requests.claim()['id'], photo['id'])
        self.assertEqual(self.store.pouch_requests.claim()['id'], listing['id'])
        done = self.store.pouch_requests.finish(listing['id'], {'state': 'complete', 'catalog': {'ids': ['6', '5'], 'more': False}})
        self.assertEqual(done['catalog']['ids'], ['6', '5'])
        for options in ({'action': 'shell'}, {'action': 'capture', 'image_id': '7'},
                        {'action': 'thumbnail', 'image_id': '../secret'}, {'url': 'http://elsewhere'}):
            with self.assertRaises(ValueError):
                photo_options(options)

    def test_authenticated_stream_receives_only_fixed_photo_request(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store, 'test-secret'))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            req = urllib.request.Request(base + '/photos/requests', data=b'{}')
            with self.assertRaises(urllib.error.HTTPError) as exc:
                urllib.request.urlopen(req)
            self.assertEqual(401, exc.exception.code)
            req.add_header('Authorization', 'Bearer test-secret')
            with urllib.request.urlopen(req) as response:
                first = json.load(response)
            wait = urllib.request.Request(base + '/photos/requests/wait', headers={'Authorization': 'Bearer test-secret'})
            with urllib.request.urlopen(wait, timeout=3) as response:
                delivered = json.loads(response.readline())
            self.assertEqual(first['id'], delivered['id'])
            self.assertEqual('photo', delivered['action'])
            self.assertEqual('running', self.store.requests.read(first['id'])['state'])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    unittest.main()

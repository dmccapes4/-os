import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Store,handler,ThreadingHTTPServer
from PIL import Image

class PhotoInbox(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.store=Store(self.temp.name)
        data=io.BytesIO(); Image.new('RGB',(32,24),'green').save(data,format='JPEG'); self.data=data.getvalue()
    def tearDown(self): self.temp.cleanup()
    def test_idempotent_upload_and_safe_model_filename(self):
        job=self.store.receive(self.data); self.assertEqual(job,self.store.receive(self.data))
        with patch.object(self.store,'describe',return_value={'title':'../../A Green / Square','caption':'Test fixture','tags':['test']}):
            self.assertTrue(self.store.process_one())
        result=self.store.read(job['id']); self.assertEqual(result['status'],'complete')
        path=Path(self.temp.name)/result['filename']; self.assertEqual(path.parent,Path(self.temp.name))
        self.assertEqual(path.read_bytes(),self.data)
        self.assertFalse(self.store.process_one())
        self.assertEqual(len(self.store.ledger.read_text().splitlines()),2)
    def test_model_unavailable_preserves_original_for_retry(self):
        job=self.store.receive(self.data)
        with patch.object(self.store,'describe',side_effect=ConnectionError('model downloading')): self.store.process_one()
        result=self.store.read(job['id']); self.assertEqual(result['status'],'queued')
        self.assertTrue((self.store.pending/result['pending']).is_file())
    def test_invalid_image_is_rejected(self):
        with self.assertRaises(Exception): self.store.receive(b'not an image')
        self.assertFalse(list(self.store.jobs.iterdir()))
    def test_png_verification_precedes_metadata_read(self):
        data=io.BytesIO(); Image.new('RGB',(24,32),'blue').save(data,format='PNG')
        job=self.store.receive(data.getvalue())
        self.assertEqual(job['image']['format'],'PNG')
        self.assertEqual(job['image']['width'],24)
    def test_authenticated_http_upload_and_status(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),handler(self.store,'test-token'))
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        base=f'http://127.0.0.1:{server.server_port}'
        try:
            req=urllib.request.Request(base+'/photos',data=self.data)
            with self.assertRaises(urllib.error.HTTPError) as exc: urllib.request.urlopen(req)
            self.assertEqual(exc.exception.code,401)
            req.add_header('Authorization','Bearer test-token')
            with urllib.request.urlopen(req) as r: self.assertEqual(r.status,202); job=json.load(r)
            req=urllib.request.Request(base+'/photos/'+job['id'],headers={'Authorization':'Bearer test-token'})
            with urllib.request.urlopen(req) as r: self.assertEqual(json.load(r)['sha256'],job['id'])
        finally: server.shutdown(); server.server_close(); thread.join()

if __name__=='__main__': unittest.main()

import base64
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest

client = runpy.run_path(str(Path(__file__).with_name('gadget-adelaine')))


class ImageClientTests(unittest.TestCase):
    def peer(self, data, corrupt=False):
        class Peer:
            def command(self, text, expected, timeout):
                if text.startswith('image-info'):
                    return f'ok image-info id=7 bytes={len(data)} sha256={hashlib.sha256(data).hexdigest()}'
                _, ident, offset, size = text.split()
                offset, size = int(offset), int(size)
                part = data[offset:offset+size]
                if corrupt:
                    part = bytes([part[0]^1]) + part[1:]
                return f'ok image-chunk id={ident} offset={offset} eof={int(offset+len(part)==len(data))} data={base64.b64encode(part).decode()}'
        return Peer()

    def test_complete_image_is_published_after_checksum(self):
        data = bytes(range(256))*3
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'7.jpg'
            self.assertEqual(client['retrieve'](self.peer(data), output=str(path)), path)
            self.assertEqual(path.read_bytes(), data)
            self.assertFalse(path.with_name('.7.jpg.ble.tmp').exists())

    def test_corrupt_transfer_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'7.jpg';path.write_bytes(b'existing')
            with self.assertRaisesRegex(ValueError,'checksum'):
                client['retrieve'](self.peer(b'new image', corrupt=True), output=str(path))
            self.assertEqual(path.read_bytes(), b'existing')
            self.assertFalse(path.with_name('.7.jpg.ble.tmp').exists())

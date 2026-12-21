import base64
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

client = runpy.run_path(str(Path(__file__).with_name('gadget-adelaine')))


class ImageClientTests(unittest.TestCase):
    def peer(self, data, corrupt=False):
        class Peer:
            def command(self, text, expected, timeout):
                kind = text.split('-')[0]
                if text.split()[0].endswith('-info'):
                    return f'ok {kind}-info id=7 bytes={len(data)} sha256={hashlib.sha256(data).hexdigest()}'
                _, ident, offset, size = text.split()
                offset, size = int(offset), int(size)
                part = data[offset:offset+size]
                if corrupt:
                    part = bytes([part[0]^1]) + part[1:]
                return f'ok {kind}-chunk id={ident} offset={offset} eof={int(offset+len(part)==len(data))} data={base64.b64encode(part).decode()}'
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

    def test_interrupted_55965_byte_image_resumes_same_id_and_offset(self):
        data = (bytes(range(256)) * 219)[:55965]
        peer = self.peer(data)
        command = peer.command
        requests = []
        failed = False

        def flaky(text, expected, timeout):
            nonlocal failed
            requests.append(text)
            if text == 'image-chunk 7 480 240' and not failed:
                failed = True
                raise ConnectionError('link lost')
            return command(text, expected, timeout)

        with patch.object(peer, 'command', side_effect=flaky), patch.object(peer, 'open', create=True) as reconnect, patch.object(peer, 'close', create=True), tempfile.TemporaryDirectory() as directory, patch('builtins.print'):
            path = Path(directory) / '7.jpg'
            client['retrieve'](peer, output=str(path))
            self.assertEqual(path.read_bytes(), data)
        reconnect.assert_called_once()
        self.assertEqual(requests[:5], ['image-info', 'image-chunk 7 0 240',
                                       'image-chunk 7 240 240', 'image-chunk 7 480 240',
                                       'image-chunk 7 480 240'])
        self.assertEqual(requests.count('image-info'), 1)

    def test_persistent_link_failure_is_bounded_and_preserves_existing_file(self):
        peer = self.peer(b'new image')
        command = peer.command

        def unavailable(text, expected, timeout):
            if text.startswith('image-chunk'):
                raise TimeoutError('radio unavailable')
            return command(text, expected, timeout)

        with patch.object(peer, 'command', side_effect=unavailable), patch.object(peer, 'open', create=True) as reconnect, patch.object(peer, 'close', create=True), tempfile.TemporaryDirectory() as directory, patch('builtins.print'):
            path = Path(directory) / '7.jpg'
            path.write_bytes(b'existing')
            with self.assertRaisesRegex(ConnectionError, 'image 7 interrupted at 0/9 bytes: radio unavailable'):
                client['retrieve'](peer, output=str(path))
            self.assertEqual(path.read_bytes(), b'existing')
            self.assertFalse(path.with_name('.7.jpg.ble.tmp').exists())
        self.assertEqual(reconnect.call_count, 2)

    def test_unknown_capture_result_never_starts_a_second_capture(self):
        # main's globals belong to run_path's module dictionary.
        main = client['main']
        with patch.dict(main.__globals__, Bluetooth=unittest.mock.MagicMock()) as namespace, patch.object(Path, 'read_text', return_value='AA:BB:CC:DD:EE:FF'), patch('sys.argv', ['gadget-adelaine', 'capture']):
            peer = namespace['Bluetooth'].return_value.__enter__.return_value
            peer.command.side_effect = ConnectionError('read failed: disconnected')
            with self.assertRaisesRegex(ConnectionError, 'capture result unknown.*Capture was not repeated'):
                main()
            peer.command.assert_called_once_with('capture', 'ok capture', timeout=55)

    def test_thumbnail_uses_only_thumbnail_bytes_and_separate_folder(self):
        data = b'thumbnail JPEG bytes' * 20
        peer = self.peer(data)
        command = peer.command
        with tempfile.TemporaryDirectory() as directory, patch.object(Path, 'home', return_value=Path(directory)), patch.object(peer, 'command', wraps=command) as requests, patch('builtins.print'):
            original = Path(directory) / 'adelaine-images/7.jpg'
            original.parent.mkdir()
            original.write_bytes(b'full size original')
            path = client['retrieve'](peer, thumbnail=True)
            self.assertEqual(path, original.parent / 'thumbnails/7.jpg')
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(original.read_bytes(), b'full size original')
            for call in requests.call_args_list:
                self.assertTrue(call.args[0].startswith('thumbnail-'))

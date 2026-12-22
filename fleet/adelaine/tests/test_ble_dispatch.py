import importlib.util
from pathlib import Path
import queue
import threading
import unittest

source = Path(__file__).resolve().parents[1] / 'ble-status/command_dispatch.py'
spec = importlib.util.spec_from_file_location('command_dispatch', source)
dispatch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dispatch)


class DispatchTests(unittest.TestCase):
    def dispatcher(self, handle, **kwargs):
        callbacks = queue.Queue()
        commands = dispatch.PeerCommands(handle, lambda fn, *args: callbacks.put((fn, args)), **kwargs)
        return commands, callbacks

    def complete(self, callbacks):
        fn, args = callbacks.get(timeout=2)
        self.assertFalse(fn(*args))

    def test_capture_and_other_peers_image_reply_stay_separate(self):
        release = threading.Event()
        self.addCleanup(release.set)

        def handle(command):
            if command == 'capture':
                if not release.wait(2):
                    raise TimeoutError('test capture was not released')
                return 'ok capture id=42'
            return 'ok image-chunk id=41 offset=0 eof=1 data=anBlZw=='

        commands, callbacks = self.dispatcher(handle)
        commands.submit('gadget', 'capture')
        commands.submit('pouch', 'image-chunk 41 0')
        self.complete(callbacks)
        self.assertEqual(commands.read('gadget'), b'ok running capture')
        expected = b'ok image-chunk id=41 offset=0 eof=1 data=anBlZw=='
        self.assertEqual(commands.read('pouch'), expected)
        self.assertEqual(commands.read('pouch', 22), expected[22:])
        # A worker cannot publish a D-Bus response until the main-loop callback.
        release.set()
        fn, args = callbacks.get(timeout=2)
        self.assertEqual(commands.read('gadget'), b'ok running capture')
        fn(*args)
        self.assertEqual(commands.read('gadget'), b'ok capture id=42')
        self.assertEqual(commands.read('pouch'), expected)
        self.assertEqual(commands.read('new-peer'), b'ok idle')

    def test_busy_peer_and_worker_limit_reject_without_queuing(self):
        release = threading.Event()
        self.addCleanup(release.set)
        calls = []

        def handle(command):
            calls.append(command)
            release.wait(2)
            return 'ok ' + command

        commands, callbacks = self.dispatcher(handle, workers=2)
        commands.submit('gadget', 'capture')
        with self.assertRaises(dispatch.BusyError):
            commands.submit('gadget', 'capture-again')
        self.assertEqual(commands.read('gadget'), b'ok running capture')
        commands.submit('pouch', 'image-info')
        with self.assertRaises(dispatch.BusyError):
            commands.submit('tablet', 'third')
        release.set()
        self.complete(callbacks)
        self.complete(callbacks)
        self.assertCountEqual(calls, ['capture', 'image-info'])
        self.assertFalse(commands.pending)

    def test_handler_exception_returns_error_and_releases_capacity(self):
        def handle(_):
            raise RuntimeError('diagnostic detail')

        commands, callbacks = self.dispatcher(handle, workers=1)
        with self.assertLogs(dispatch.LOG, 'ERROR') as logs:
            commands.submit('gadget', 'capture')
            self.complete(callbacks)
        self.assertIn('diagnostic detail', '\n'.join(logs.output))
        self.assertTrue(commands.read('gadget').startswith(b'err camera command failed'))
        self.assertFalse(commands.pending)

    def test_peer_cache_is_bounded_without_evicting_pending_command(self):
        release = threading.Event()
        self.addCleanup(release.set)

        def handle(command):
            if command == 'capture':
                release.wait(2)
            return 'ok ' + command

        commands, callbacks = self.dispatcher(handle, peers=2)
        commands.submit('gadget', 'capture')
        commands.submit('old-peer', 'status')
        self.complete(callbacks)
        commands.submit('pouch', 'status')
        self.complete(callbacks)
        self.assertEqual(set(commands.responses), {'gadget', 'pouch'})
        self.assertEqual(commands.read('gadget'), b'ok running capture')
        self.assertEqual(commands.read('old-peer'), b'ok idle')
        release.set()
        self.complete(callbacks)

    def test_bad_long_read_offsets_are_refused(self):
        commands, _ = self.dispatcher(lambda _: 'ok')
        for offset in (-1, 100):
            with self.assertRaises(ValueError):
                commands.read('gadget', offset)

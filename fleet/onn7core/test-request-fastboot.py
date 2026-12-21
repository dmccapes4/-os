#!/usr/bin/env python3
"""Test the supported serial boot-mode exchange using pseudoterminals."""
import importlib.util
import errno
import os
from pathlib import Path
import pty
import select
import threading
import time
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location(
    'request_fastboot', Path(__file__).with_name('request-fastboot.py'))
client = importlib.util.module_from_spec(spec)
spec.loader.exec_module(client)


class BootModeTests(unittest.TestCase):
    def exchange(self, response, denials=0):
        master, slave = pty.openpty()
        errors = []

        def preloader():
            try:
                time.sleep(0.05)
                os.write(master, b'READY')
                readable, _, _ = select.select([master], [], [], 1)
                assert readable and os.read(master, 8) == b'FASTBOOT'
                os.write(master, response)
            except Exception as exc:
                errors.append(exc)

        worker = threading.Thread(target=preloader)
        worker.start()
        original_open = os.open

        def delayed_permissions(*args, **kwargs):
            nonlocal denials
            if denials:
                denials -= 1
                raise PermissionError(errno.EACCES, 'Device permissions not ready')
            return original_open(*args, **kwargs)

        try:
            with mock.patch.object(client.os, 'open', side_effect=delayed_permissions):
                return client.request(os.ttyname(slave), timeout=1)
        finally:
            worker.join(2)
            os.close(master)
            os.close(slave)
            self.assertFalse(worker.is_alive())
            self.assertEqual(errors, [])

    def test_standard_mode_request(self):
        self.assertTrue(self.exchange(b'TOOBTSAF'))

    def test_authentication_request_stops(self):
        with self.assertRaises(PermissionError):
            self.exchange(b'METASLA')

    def test_waits_for_device_permissions(self):
        self.assertTrue(self.exchange(b'TOOBTSAF', denials=3))


if __name__ == '__main__':
    unittest.main()

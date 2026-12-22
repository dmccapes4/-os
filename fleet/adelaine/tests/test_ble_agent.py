"""Exercise peer routing without a host Bluetooth adapter or native D-Bus.

These binding substitutes test our routing, not BlueZ interoperability; that
still requires the native device test before deployment is called qualified.
"""
import importlib.util
from importlib.machinery import SourceFileLoader
import os
from pathlib import Path
import queue
import sys
import threading
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


class DBusError(Exception):
    def __init__(self, message='', name=None):
        super().__init__(message)
        self.name = name


class Object:
    def __init__(self, *args):
        pass


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.callbacks = queue.Queue()
        modules = {name: ModuleType(name) for name in (
            'dbus', 'dbus.service', 'dbus.exceptions', 'dbus.mainloop',
            'dbus.mainloop.glib', 'gi', 'gi.repository')}
        dbus = modules['dbus']
        dbus.service = modules['dbus.service']
        dbus.exceptions = modules['dbus.exceptions']
        dbus.mainloop = modules['dbus.mainloop']
        dbus.mainloop.glib = modules['dbus.mainloop.glib']
        dbus.service.Object = Object
        dbus.service.method = dbus.service.signal = lambda *args, **kwargs: lambda fn: fn
        dbus.exceptions.DBusException = DBusError
        dbus.Array = lambda values, **kwargs: list(values)
        dbus.Byte = int
        modules['gi.repository'].GLib = SimpleNamespace(
            idle_add=lambda fn, *args: self.callbacks.put((fn, args)))
        spec = importlib.util.spec_from_file_location('command_dispatch', ROOT / 'ble-status/command_dispatch.py')
        dispatch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dispatch)
        modules['command_dispatch'] = dispatch
        bindings = patch.dict(sys.modules, modules)
        bindings.start()
        self.addCleanup(bindings.stop)
        environment = patch.dict(os.environ, {'ADELAINE_BLE_CAMERA_ONLY': '1'})
        environment.start()
        self.addCleanup(environment.stop)
        loader = SourceFileLoader('camera_ble_agent_test', str(ROOT / 'bin/adelaine-ble-agent'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        self.agent = importlib.util.module_from_spec(spec)
        loader.exec_module(self.agent)
        self.status = self.agent.StatusCharacteristic(None, Mock())

    def complete(self):
        fn, args = self.callbacks.get(timeout=2)
        fn(*args)

    def read(self, peer, **options):
        return bytes(self.status.ReadValue({'device': peer, **options}))

    def test_device_options_route_full_and_offset_reads_to_the_correct_peer(self):
        handle = Mock(side_effect=lambda raw: 'ok ' + raw)
        with patch.object(self.agent, 'handle_command', handle):
            command = self.agent.CommandCharacteristic(None, Mock(), self.status)
            command.WriteValue(b'image-info 41', {'device': '/gadget'})
            command.WriteValue(b'capture', {'device': '/pouch'})
            self.complete()
            self.complete()
        self.assertEqual(self.read('/gadget'), b'ok image-info 41')
        self.assertEqual(self.read('/pouch'), b'ok capture')
        self.assertEqual(self.read('/gadget', offset=3), b'image-info 41')
        self.assertEqual(self.read('/tablet'), b'ok idle')
        with self.assertRaises(DBusError) as error:
            self.read('/gadget', offset=1000)
        self.assertEqual(error.exception.name, 'org.bluez.Error.InvalidOffset')

    def test_busy_write_is_refused_without_replacing_the_running_response(self):
        release = threading.Event()
        def handle(_):
            release.wait(2)
            return 'ok capture id=42'
        with patch.object(self.agent, 'handle_command', side_effect=handle):
            command = self.agent.CommandCharacteristic(None, Mock(), self.status)
            command.WriteValue(b'capture', {'device': '/gadget'})
            try:
                with self.assertRaises(DBusError) as error:
                    command.WriteValue(b'capture', {'device': '/gadget'})
                self.assertEqual(error.exception.name, 'org.bluez.Error.InProgress')
                self.assertEqual(self.read('/gadget'), b'ok running capture')
            finally:
                release.set()
                self.complete()
        self.assertEqual(self.read('/gadget'), b'ok capture id=42')

    def test_missing_peer_and_oversized_commands_never_reach_the_handler(self):
        with patch.object(self.agent, 'handle_command') as handle:
            command = self.agent.CommandCharacteristic(None, Mock(), self.status)
            for raw, options in [(b'capture', {}), (b'x' * 129, {'device': '/gadget'})]:
                with self.assertRaises(self.agent.InvalidArgsException):
                    command.WriteValue(raw, options)
            with self.assertRaises(self.agent.InvalidArgsException):
                self.status.ReadValue({})
            handle.assert_not_called()

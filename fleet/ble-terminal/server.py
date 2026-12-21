#!/usr/bin/env python3
"""Advertise one SSH byte stream over BLE; never implements a shell or login."""
import argparse
import logging
import signal
import socket
import dbus
import dbus.service
import dbus.mainloop.glib
from gi.repository import GLib
from protocol import SERVICE, RX, TX

BLUEZ = 'org.bluez'
PROPS = 'org.freedesktop.DBus.Properties'
OBJECTS = 'org.freedesktop.DBus.ObjectManager'
SVC = 'org.bluez.GattService1'
CHAR = 'org.bluez.GattCharacteristic1'
ADV = 'org.bluez.LEAdvertisement1'
ROOT = '/org/fleet/terminal'
LOG = logging.getLogger('fleet-ble-terminal')

class Busy(dbus.exceptions.DBusException):
    _dbus_error_name = 'org.bluez.Error.InProgress'

class Failed(dbus.exceptions.DBusException):
    _dbus_error_name = 'org.bluez.Error.Failed'

class Properties(dbus.service.Object):
    def __init__(self, bus, path, interface, values):
        super().__init__(bus, path)
        self.path, self.interface, self.values = path, interface, values

    @dbus.service.method(PROPS, in_signature='s', out_signature='a{sv}')
    def GetAll(self, interface):
        if interface != self.interface:
            raise Failed('Unknown interface')
        return self.values

    @dbus.service.signal(PROPS, signature='sa{sv}as')
    def PropertiesChanged(self, interface, changed, invalidated):
        pass

class Bridge:
    def __init__(self, port):
        self.port, self.sock, self.peer = port, None, None
        self.watch = self.timer = None
        self.tx = None

    def close(self):
        for source in (self.watch, self.timer):
            if source is not None:
                GLib.source_remove(source)
        self.watch = self.timer = None
        if self.sock:
            self.sock.close()
        self.sock = self.peer = None

    def write(self, data, peer):
        if self.peer is not None and peer != self.peer:
            raise Busy('Another peer owns the SSH stream')
        try:
            if self.sock is None:
                # Fixed destination: this service is not an arbitrary TCP relay.
                self.sock = socket.create_connection(('127.0.0.1', self.port), timeout=2)
                self.sock.settimeout(.5)
                self.peer = peer
                self.resume()
                LOG.info('SSH transport opened for %s', peer)
            self.sock.sendall(data)
        except OSError as exc:
            self.close()
            raise Failed(str(exc)) from exc

    def resume(self):
        self.timer = None
        if self.sock and self.tx.values['Notifying'] and self.watch is None:
            self.watch = GLib.io_add_watch(self.sock.fileno(),
                GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.readable)
        return False

    def readable(self, _fd, condition):
        self.watch = None
        try:
            if condition & GLib.IO_ERR:
                raise OSError('SSH socket error')
            data = self.sock.recv(20)
            if not data:
                self.close()
                return False
            self.tx.PropertiesChanged(CHAR, {'Value': dbus.Array(data, signature='y')}, [])
            # Pace only while data flows. No idle polling or unbounded queue.
            self.timer = GLib.timeout_add(10, self.resume)
        except OSError:
            LOG.exception('SSH stream ended')
            self.close()
        return False

class Receive(Properties):
    def __init__(self, bus, bridge):
        super().__init__(bus, ROOT + '/service/rx', CHAR,
            {'UUID': RX, 'Service': dbus.ObjectPath(ROOT + '/service'),
             'Flags': dbus.Array(['write'], signature='s')})
        self.bridge = bridge

    @dbus.service.method(CHAR, in_signature='aya{sv}', out_signature='')
    def WriteValue(self, value, options):
        peer = str(options.get('device', ''))
        if not peer:
            raise Failed('Device identity is missing')
        self.bridge.write(bytes(value), peer)

class Transmit(Properties):
    def __init__(self, bus, bridge):
        super().__init__(bus, ROOT + '/service/tx', CHAR,
            {'UUID': TX, 'Service': dbus.ObjectPath(ROOT + '/service'),
             'Flags': dbus.Array(['notify'], signature='s'), 'Notifying': dbus.Boolean(False)})
        self.bridge = bridge
        bridge.tx = self

    @dbus.service.method(CHAR, in_signature='', out_signature='')
    def StartNotify(self):
        self.values['Notifying'] = dbus.Boolean(True)
        self.PropertiesChanged(CHAR, {'Notifying': dbus.Boolean(True)}, [])
        self.bridge.resume()

    @dbus.service.method(CHAR, in_signature='', out_signature='')
    def StopNotify(self):
        self.values['Notifying'] = dbus.Boolean(False)
        self.bridge.close()
        self.PropertiesChanged(CHAR, {'Notifying': dbus.Boolean(False)}, [])

class Application(dbus.service.Object):
    def __init__(self, bus, bridge):
        super().__init__(bus, ROOT)
        self.objects = [Properties(bus, ROOT + '/service', SVC,
            {'UUID': SERVICE, 'Primary': dbus.Boolean(True)}), Receive(bus, bridge), Transmit(bus, bridge)]

    @dbus.service.method(OBJECTS, out_signature='a{oa{sa{sv}}}')
    def GetManagedObjects(self):
        return {obj.path: {obj.interface: obj.values} for obj in self.objects}

class Advertisement(Properties):
    def __init__(self, bus, name):
        super().__init__(bus, ROOT + '/advertisement', ADV,
            {'Type': 'peripheral', 'ServiceUUIDs': dbus.Array([SERVICE], signature='s'),
             'LocalName': name})

    @dbus.service.method(ADV, in_signature='', out_signature='')
    def Release(self):
        LOG.info('BLE advertisement released')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', default=socket.gethostname())
    parser.add_argument('--ssh-port', type=int, default=22)
    args = parser.parse_args()
    if not args.name or len(args.name.encode()) > 26:
        parser.error('Use a short fleet hostname (26 bytes maximum)')
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    objects = dbus.Interface(bus.get_object(BLUEZ, '/'), OBJECTS).GetManagedObjects()
    adapters = [path for path, interfaces in objects.items()
                if 'org.bluez.GattManager1' in interfaces and 'org.bluez.LEAdvertisingManager1' in interfaces]
    if not adapters:
        raise SystemExit('No BlueZ adapter supports both GATT and advertising')
    adapter = adapters[0]
    props = dbus.Interface(bus.get_object(BLUEZ, adapter), PROPS)
    if not props.Get('org.bluez.Adapter1', 'Powered'):
        raise SystemExit('Bluetooth is off; enable it explicitly before starting fleet BLE')
    bridge = Bridge(args.ssh_port)
    app = Application(bus, bridge)
    advert = Advertisement(bus, args.name)
    manager = bus.get_object(BLUEZ, adapter)
    def properties_changed(interface, changed, _invalidated, path=None):
        if interface == 'org.bluez.Device1' and path == bridge.peer and 'Connected' in changed and not changed['Connected']:
            bridge.close()
    bus.add_signal_receiver(properties_changed, dbus_interface=PROPS,
                            signal_name='PropertiesChanged', path_keyword='path')
    loop = GLib.MainLoop()
    registered = set()
    failures = []
    def failed(error):
        LOG.error('BlueZ registration: %s', error)
        failures.append(str(error))
        loop.quit()
    def advertised():
        registered.add('advertisement')
        LOG.info('Advertising %s: SSH over fleet BLE', args.name)
    def application_ready():
        registered.add('application')
        dbus.Interface(manager, 'org.bluez.LEAdvertisingManager1').RegisterAdvertisement(
            advert.path, {}, reply_handler=advertised, error_handler=failed)
    dbus.Interface(manager, 'org.bluez.GattManager1').RegisterApplication(
        ROOT, {}, reply_handler=application_ready, error_handler=failed)
    for sig in (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (loop.quit(), False)[1])
    try:
        loop.run()
    finally:
        bridge.close()
        if 'advertisement' in registered:
            dbus.Interface(manager, 'org.bluez.LEAdvertisingManager1').UnregisterAdvertisement(advert.path)
        if 'application' in registered:
            dbus.Interface(manager, 'org.bluez.GattManager1').UnregisterApplication(ROOT)
    if failures:
        raise SystemExit(1)

if __name__ == '__main__':
    main()

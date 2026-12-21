"""Adelaine camera client through public BlueZ D-Bus APIs (python3-dbus)."""
import time
from adelaine_le import Bluetooth as GatttoolBluetooth, CMD_UUID, STATUS_UUID, ReadError


class Bluetooth(GatttoolBluetooth):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.bus = None
        self.device = None
        self.owned_connection = False

    def open(self):
        import dbus
        self.dbus = dbus
        self.bus = dbus.SystemBus(private=True)
        manager = dbus.Interface(self.bus.get_object('org.bluez', '/'), 'org.freedesktop.DBus.ObjectManager')
        objects = manager.GetManagedObjects()
        adapters = [path for path, values in objects.items() if 'org.bluez.Adapter1' in values]
        if not adapters:
            raise ConnectionError('No Bluetooth controller available')
        adapter_path = adapters[0]
        adapter = dbus.Interface(self.bus.get_object('org.bluez', adapter_path), 'org.bluez.Adapter1')
        deadline = time.monotonic() + self.connect_timeout
        peer = None
        scanning = False
        try:
            while time.monotonic() < deadline:
                objects = manager.GetManagedObjects()
                peers = [(path, values['org.bluez.Device1']) for path, values in objects.items()
                         if path.startswith(adapter_path + '/') and 'org.bluez.Device1' in values
                         and str(values['org.bluez.Device1'].get('Address', '')).lower() == self.address.lower()]
                if peers:
                    peer, properties = peers[0]
                    break
                if not scanning:
                    adapter.SetDiscoveryFilter({'Transport': dbus.String('le')})
                    adapter.StartDiscovery()
                    scanning = True
                time.sleep(.2)
        except dbus.DBusException as error:
            raise ConnectionError(str(error)) from error
        finally:
            if scanning:
                adapter.StopDiscovery()
        if peer is None:
            raise ConnectionError('Adelaine not found in BLE scan')
        self.device = dbus.Interface(self.bus.get_object('org.bluez', peer), 'org.bluez.Device1')
        properties_api = dbus.Interface(self.bus.get_object('org.bluez', peer), 'org.freedesktop.DBus.Properties')
        try:
            if 'PreferredBearer' not in properties:
                raise ConnectionError('BlueZ PreferredBearer unavailable; enable Experimental=true for explicit LE selection')
            properties_api.Set('org.bluez.Device1', 'PreferredBearer', dbus.String('le'))
            if not properties.get('Connected', False):
                self.owned_connection = True
                self.device.Connect(timeout=self.connect_timeout)
            deadline = time.monotonic() + self.connect_timeout
            while time.monotonic() < deadline:
                if properties_api.Get('org.bluez.Device1', 'ServicesResolved'):
                    break
                time.sleep(.2)
            handles = {str(values['org.bluez.GattCharacteristic1']['UUID']).lower(): path
                       for path, values in manager.GetManagedObjects().items()
                       if path.startswith(peer + '/') and 'org.bluez.GattCharacteristic1' in values}
            if CMD_UUID not in handles or STATUS_UUID not in handles:
                raise ConnectionError('Adelaine camera characteristics were not resolved over BLE')
            self.command_characteristic = dbus.Interface(self.bus.get_object('org.bluez', handles[CMD_UUID]), 'org.bluez.GattCharacteristic1')
            self.status_characteristic = dbus.Interface(self.bus.get_object('org.bluez', handles[STATUS_UUID]), 'org.bluez.GattCharacteristic1')
        except dbus.DBusException as error:
            raise ConnectionError(str(error)) from error

    def write_command(self, command, timeout):
        try:
            self.command_characteristic.WriteValue(self.dbus.ByteArray(command.encode()),
                                                   {'type': self.dbus.String('request')}, timeout=timeout)
        except self.dbus.DBusException as error:
            raise ConnectionError(str(error)) from error

    def read_status(self, timeout):
        try:
            return bytes(self.status_characteristic.ReadValue({}, timeout=timeout)).decode()
        except self.dbus.DBusException as error:
            if 'ATT error' in str(error):
                raise ReadError(str(error)) from error
            raise ConnectionError(str(error)) from error

    def close(self):
        if self.device is not None and self.owned_connection:
            try:
                self.device.Disconnect(timeout=3)
            except self.dbus.DBusException:
                pass
        self.device = None
        self.owned_connection = False
        if self.bus is not None:
            self.bus.close()
            self.bus = None

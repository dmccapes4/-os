"""Grafo's Bluetooth link, through BlueZ on the system bus."""
import asyncio

from dbus_fast import BusType, Message, MessageType, Variant
from dbus_fast.aio import MessageBus

NAME = 'Grafo'
DEVICE, ADAPTER = 'org.bluez.Device1', 'org.bluez.Adapter1'


class Grafo:
    def __init__(self):
        self.bus = None

    async def call(self, path, interface, member, signature='', body=(), timeout=15):
        if self.bus is None or not self.bus.connected:
            self.bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        reply = await asyncio.wait_for(self.bus.call(Message(
            destination='org.bluez', path=path, interface=interface, member=member,
            signature=signature, body=list(body))), timeout)
        if reply.message_type is MessageType.ERROR:
            raise RuntimeError(str(reply.body[0]) if reply.body else reply.error_name)
        return reply.body

    async def look(self):
        """The powered adapter's path, or None, and every Grafo BlueZ knows."""
        objects = (await self.call('/', 'org.freedesktop.DBus.ObjectManager', 'GetManagedObjects'))[0]
        adapter, found = None, {}
        for path, interfaces in objects.items():
            if interfaces.get(ADAPTER, {}).get('Powered', Variant('b', False)).value:
                adapter = adapter or path
            device = {k: v.value for k, v in interfaces.get(DEVICE, {}).items()}
            if device.get('Name') == NAME:
                found[path] = device
        return adapter, found

    async def state(self):
        adapter, found = await self.look()
        if adapter is None:
            return 'NO RADIO'
        return 'LINKED' if any(d['Connected'] and d['Paired'] for d in found.values()) else 'NO LINK'

    async def link(self, note, seconds=30):
        """Find Grafo, pair if it is new, and connect."""
        adapter, _ = await self.look()
        if adapter is None:
            raise RuntimeError('Bluetooth is off')
        await self.call(adapter, ADAPTER, 'SetDiscoveryFilter', 'a{sv}', [{'Transport': Variant('s', 'le')}])
        await self.call(adapter, ADAPTER, 'StartDiscovery')
        path = None
        try:
            for _ in range(seconds):
                await asyncio.sleep(1)
                _, found = await self.look()
                # Only a device heard in this scan has a signal strength.
                near = {p: d for p, d in found.items() if d['Connected'] or 'RSSI' in d}
                if near:
                    path = max(near, key=lambda p: (near[p]['Connected'], near[p].get('RSSI', -999)))
                    break
        finally:
            await self.call(adapter, ADAPTER, 'StopDiscovery')
        if path is None:
            raise RuntimeError('not heard. Turn it on; if it was paired elsewhere, use its pairing mode')
        if not near[path]['Paired']:
            note('GRAFO: heard, pairing')
            await self.call(path, DEVICE, 'Pair', timeout=40)
        await self.call(path, 'org.freedesktop.DBus.Properties', 'Set', 'ssv',
                        [DEVICE, 'Trusted', Variant('b', True)])
        _, found = await self.look()
        if not found[path]['Connected']:
            await self.call(path, DEVICE, 'Connect', timeout=30)
            _, found = await self.look()
        if not (found[path]['Connected'] and found[path]['Paired']):
            raise RuntimeError('the link dropped')

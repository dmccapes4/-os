#!/usr/bin/env python3
"""OpenSSH ProxyCommand: ordered stdin/stdout bytes over the fleet BLE service."""
import argparse
import asyncio
import json
import os
import signal
import sys
from bleak import BleakClient, BleakScanner
from protocol import SERVICE, RX, TX

async def discover(timeout):
    found = await BleakScanner.discover(timeout=timeout, return_adv=True)
    return [(device, advert) for device, advert in found.values()
            if SERVICE in [uuid.lower() for uuid in advert.service_uuids]]

async def proxy(name, address, timeout):
    print(f'Fleet BLE: looking for {name}', file=sys.stderr, flush=True)
    if address:
        # A saved observation avoids a full scan delay on every reconnect.
        peer = await BleakScanner.find_device_by_filter(
            lambda device, advert: device.address.casefold() == address.casefold()
            and SERVICE in [uuid.lower() for uuid in advert.service_uuids], timeout=timeout)
        matches = [peer] if peer else []
    else:
        candidates = await discover(timeout)
        matches = [device for device, advert in candidates
                   if (advert.local_name or device.name or '').casefold() == name.casefold()]
    if len(matches) != 1:
        raise RuntimeError(f'Expected one {name!r} fleet BLE service; found {len(matches)}. Run fleet scan.')
    print(f'Fleet BLE: connecting to {matches[0].address}', file=sys.stderr, flush=True)
    loop = asyncio.get_running_loop()
    disconnected = asyncio.Event()
    incoming = asyncio.Queue(maxsize=16)
    stdin_fd = sys.stdin.fileno()
    previous_blocking = os.get_blocking(stdin_fd)
    paused = False
    stdin_eof = False

    def readable():
        nonlocal paused, stdin_eof
        try:
            data = os.read(stdin_fd, 1024)
        except BlockingIOError:
            return
        incoming.put_nowait(data)
        stdin_eof = not data
        if not data or incoming.full():
            loop.remove_reader(stdin_fd)
            paused = True

    def received(_characteristic, data):
        view = memoryview(data)
        while view:
            view = view[os.write(sys.stdout.fileno(), view):]

    async with BleakClient(matches[0], timeout=timeout,
                           disconnected_callback=lambda _: loop.call_soon_threadsafe(disconnected.set)) as client:
        await client.start_notify(TX, received)
        # An empty write opens the peer's fixed localhost SSH socket.
        await client.write_gatt_char(RX, b'', response=True)
        print('Fleet BLE: SSH byte stream opened', file=sys.stderr, flush=True)
        os.set_blocking(stdin_fd, False)
        loop.add_reader(stdin_fd, readable)

        async def send():
            nonlocal paused
            while True:
                data = await incoming.get()
                if not data:
                    return
                if paused and not stdin_eof:
                    loop.add_reader(stdin_fd, readable)
                    paused = False
                # ATT MTU 23 is supported on every peer; no private Bleak APIs.
                for offset in range(0, len(data), 20):
                    await client.write_gatt_char(RX, data[offset:offset + 20], response=True)

        writer = asyncio.create_task(send())
        lost = asyncio.create_task(disconnected.wait())
        try:
            done, pending = await asyncio.wait([writer, lost], return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            for task in done:
                task.result()
            if lost in done:
                raise RuntimeError('Fleet BLE link disconnected')
        finally:
            loop.remove_reader(stdin_fd)
            os.set_blocking(stdin_fd, previous_blocking)
            for task in (writer, lost):
                task.cancel()
            await asyncio.gather(writer, lost, return_exceptions=True)

async def main():
    # OpenSSH terminates its ProxyCommand when a connection ends or times out.
    # Let the async context disconnect BlueZ instead of leaving an orphan link
    # that prevents the peripheral from advertising for the next connection.
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    for sig in (signal.SIGTERM, signal.SIGHUP):
        loop.add_signal_handler(sig, task.cancel)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', nargs='?')
    parser.add_argument('--address')
    parser.add_argument('--scan', action='store_true')
    parser.add_argument('--timeout', type=float, default=12)
    args = parser.parse_args()
    if args.scan:
        print(json.dumps([{'name': advert.local_name or device.name, 'address': device.address,
                           'rssi': advert.rssi} for device, advert in await discover(args.timeout)], indent=2))
    elif args.name:
        await proxy(args.name, args.address, args.timeout)
    else:
        parser.error('Choose a fleet hostname or --scan')

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
    except asyncio.CancelledError:
        raise SystemExit(143)
    except Exception as exc:
        print(f'Fleet BLE: {type(exc).__name__}: {exc or "connection timed out"}', file=sys.stderr)
        raise SystemExit(1)

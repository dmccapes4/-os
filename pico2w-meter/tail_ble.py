#!/usr/bin/env python3
"""
Connect to "Pico2W-Meter" over BLE, subscribe to 0x7051 notifications
(which also triggers the 37.4 MHz BLE crystal rosc_scale pull-in burst),
and stream live JSON lines to stdout. Optionally send a command first
(e.g. ./tail_ble.py CLOCK).
"""
import asyncio
import signal
import subprocess
import sys
from bleak import BleakClient, BleakScanner

DEVICE_NAME     = "Pico2W-Meter"
METER_CHAR_UUID = "00007051-0000-1000-8000-00805f9b34fb"
CLOCK_CHAR_UUID = "00007052-0000-1000-8000-00805f9b34fb"
CMD_CHAR_UUID   = "00007053-0000-1000-8000-00805f9b34fb"


def disconnect_stale_bluez_session() -> None:
    try:
        out = subprocess.check_output(
            ["bluetoothctl", "devices", "Connected"], text=True, timeout=3
        )
        for line in out.splitlines():
            if DEVICE_NAME in line:
                parts = line.split()
                if len(parts) >= 2:
                    subprocess.run(
                        ["bluetoothctl", "disconnect", parts[1]],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=4,
                    )
    except Exception:
        pass


async def main() -> int:
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        loop.add_signal_handler(sig, stop_event.set)

    print(f"Scanning for {DEVICE_NAME}...", file=sys.stderr)
    dev = await BleakScanner.find_device_by_name(DEVICE_NAME, timeout=6.0)
    if dev is None:
        disconnect_stale_bluez_session()
        await asyncio.sleep(0.5)
        dev = await BleakScanner.find_device_by_name(DEVICE_NAME, timeout=8.0)

    if dev is None:
        print(f"Could not find {DEVICE_NAME} (check Pico power).", file=sys.stderr)
        return 1

    print(f"Connected: {dev.address} ({dev.name})", file=sys.stderr)
    async with BleakClient(dev) as client:
        def on_notify(_sender, data: bytearray) -> None:
            text = data.decode("utf-8", errors="replace")
            sys.stdout.write(text)
            if not text.endswith("\n"):
                sys.stdout.write("\n")
            sys.stdout.flush()

        await client.start_notify(METER_CHAR_UUID, on_notify)

        if len(sys.argv) > 1:
            cmd = " ".join(sys.argv[1:]).strip()
            if cmd.upper() == "CLOCK":
                clk = await client.read_gatt_char(CLOCK_CHAR_UUID)
                sys.stdout.write(clk.decode("utf-8", errors="replace").rstrip("\n") + "\n")
                sys.stdout.flush()
            else:
                await client.write_gatt_char(
                    CMD_CHAR_UUID, (cmd + "\n").encode("ascii"), response=False
                )

        await stop_event.wait()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

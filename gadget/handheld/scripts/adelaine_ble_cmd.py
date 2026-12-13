#!/usr/bin/env python3
"""Send a command to Adelaine over BLE GATT (Gadget central).

Requires: pip/apt package providing `bleak` on the handheld.
  Service  a1e10001-ade1-4000-8000-00000000ade1
  Command  a1e10002-ade1-4000-8000-00000000ade1
  Status   a1e10003-ade1-4000-8000-00000000ade1
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time

SERVICE_UUID = "a1e10001-ade1-4000-8000-00000000ade1"
CMD_UUID = "a1e10002-ade1-4000-8000-00000000ade1"
STATUS_UUID = "a1e10003-ade1-4000-8000-00000000ade1"


async def _run(cmd: str, timeout: float, name_hint: str) -> int:
    try:
        from bleak import BleakClient, BleakScanner
    except ImportError:
        print("bleak is not installed. On gadget: sudo apt install python3-bleak || pip3 install bleak", file=sys.stderr)
        return 2

    print(f"Scanning for Adelaine BLE ({name_hint!r} / service {SERVICE_UUID})...")
    device = await BleakScanner.find_device_by_filter(
        lambda d, ad: (
            (d.name and name_hint.lower() in d.name.lower())
            or (SERVICE_UUID.lower() in {u.lower() for u in (ad.service_uuids or [])})
        ),
        timeout=min(timeout, 20.0),
    )
    if device is None:
        print("Adelaine BLE peripheral not found.", file=sys.stderr)
        return 1

    print(f"Connecting to {device.name or 'adelaine'} [{device.address}]...")
    status_holder: list[str] = []

    def _on_status(_sender: int, data: bytearray) -> None:
        status_holder.append(bytes(data).decode("utf-8", errors="replace"))

    async with BleakClient(device, timeout=timeout) as client:
        try:
            await client.start_notify(STATUS_UUID, _on_status)
        except Exception:
            pass
        # Prefer write-without-response — agent runs long cmds on a thread.
        try:
            await client.write_gatt_char(CMD_UUID, cmd.encode("utf-8"), response=False)
        except Exception:
            await client.write_gatt_char(CMD_UUID, cmd.encode("utf-8"), response=True)
        deadline = time.monotonic() + max(8.0, timeout - 5.0)
        last = ""
        while time.monotonic() < deadline:
            if status_holder:
                last = status_holder[-1].strip()
                # Skip the immediate ack; wait for final connect/status payload.
                if last.startswith("ok running"):
                    await asyncio.sleep(0.3)
                    continue
                if last.startswith("ok") or last.startswith("err"):
                    print(last)
                    return 0 if last.startswith("ok") else 1
            await asyncio.sleep(0.25)
        if not last:
            try:
                raw = await client.read_gatt_char(STATUS_UUID)
                last = bytes(raw).decode("utf-8", errors="replace").strip()
            except Exception as exc:
                print(f"wrote {cmd!r} but could not read status: {exc}", file=sys.stderr)
                return 0
        print(last)
        return 0 if last.startswith("ok") else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Write a command to Adelaine over BLE")
    ap.add_argument("command", help="home|hotspot|disconnect|status|start|led-toggle|led-off|ble-off|...")
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--name", default="adelaine")
    args = ap.parse_args()
    try:
        return asyncio.run(_run(args.command, args.timeout, args.name))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())

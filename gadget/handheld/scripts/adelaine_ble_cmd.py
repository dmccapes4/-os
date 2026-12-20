#!/usr/bin/env python3
"""Send a command to Adelaine over BLE GATT (Gadget central).

Requires installed Bleak for discovery and BlueZ gatttool for explicit LE control.
  Service  a1e10001-ade1-4000-8000-00000000ade1
  Command  a1e10002-ade1-4000-8000-00000000ade1
  Status   a1e10003-ade1-4000-8000-00000000ade1
"""

from __future__ import annotations

import argparse
import asyncio
import base64
from pathlib import Path
import re
import subprocess
import sys
import time
from types import SimpleNamespace

SERVICE_UUID = "a1e10001-ade1-4000-8000-00000000ade1"
CMD_UUID = "a1e10002-ade1-4000-8000-00000000ade1"
STATUS_UUID = "a1e10003-ade1-4000-8000-00000000ade1"


async def _find_adelaine(timeout: float, name_hint: str):
    address_file = Path('/etc/adelaine-ble-address')
    if address_file.exists():
        address = address_file.read_text().strip()
        if not re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}', address):
            raise ValueError('invalid saved Adelaine BLE address')
        return SimpleNamespace(address=address, name='adelaine')
    from bleak import BleakScanner

    return await BleakScanner.find_device_by_filter(
        lambda d, ad: (
            (d.name and name_hint.lower() in d.name.lower())
            or (SERVICE_UUID.lower() in {u.lower() for u in (ad.service_uuids or [])})
        ),
        timeout=min(timeout, 20.0),
    )


async def _pull_image(timeout: float, name_hint: str, output: str | None) -> int:
    print("Locating Adelaine BLE (saved address or service discovery)...")
    device = await _find_adelaine(timeout, name_hint)
    if device is None:
        print("Adelaine BLE peripheral not found.", file=sys.stderr)
        return 1

    from adelaine_le import Bluetooth
    with Bluetooth(device.address) as client:
        async def command(command_text: str, prefix: str) -> str:
            return await asyncio.to_thread(client.command, command_text, prefix, timeout)

        info = await command("image-info", "ok image-info")
        match = re.fullmatch(r"ok image-info id=([1-9][0-9]*) bytes=([1-9][0-9]*)", info)
        if not match:
            print(info, file=sys.stderr)
            return 1
        image_id, total_text = match.groups()
        total = int(total_text)
        destination = Path(output).expanduser() if output else Path.home() / "adelaine-images" / f"{image_id}.jpg"
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.ble.tmp")
        offset = 0
        try:
            with temporary.open("wb") as stream:
                while offset < total:
                    reply = await command(f"image-chunk {image_id} {offset} 240", "ok image-chunk")
                    if reply.startswith("err"):
                        print(reply, file=sys.stderr)
                        return 1
                    data_match = re.fullmatch(
                        rf"ok image-chunk id={image_id} offset=([0-9]+) eof=([01]) data=(.*)", reply
                    )
                    if not data_match:
                        print(f"invalid image chunk at offset {offset}", file=sys.stderr)
                        return 1
                    returned_offset, eof, encoded = data_match.groups()
                    if int(returned_offset) != offset:
                        print(f"unexpected image offset {returned_offset} (wanted {offset})", file=sys.stderr)
                        return 1
                    chunk = base64.b64decode(encoded, validate=True)
                    if not chunk:
                        print("empty image chunk", file=sys.stderr)
                        return 1
                    stream.write(chunk)
                    offset += len(chunk)
                    if eof == "1":
                        break
            if offset != total:
                print(f"short image: received {offset} of {total} bytes", file=sys.stderr)
                return 1
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"Saved BLE image {image_id} ({total} bytes) to {destination}")
    return 0


async def _run(cmd: str, timeout: float, name_hint: str) -> int:
    print("Locating Adelaine BLE (saved address or service discovery)...")
    device = await _find_adelaine(timeout, name_hint)
    if device is None:
        print("Adelaine BLE peripheral not found.", file=sys.stderr)
        return 1

    print(f"Connecting to {device.name or 'adelaine'} [{device.address}]...")
    from adelaine_le import Bluetooth
    with Bluetooth(device.address) as client:
        reply = await asyncio.to_thread(client.command, cmd, 'ok', timeout)
        print(reply)
        return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Write a command to Adelaine over BLE")
    ap.add_argument("command", help="home|hotspot|disconnect|status|start|image-pull|...")
    ap.add_argument("--output", help="destination for image-pull")
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--name", default="adelaine")
    args = ap.parse_args()
    try:
        if args.command in ("image-pull", "pull-image"):
            return asyncio.run(_pull_image(args.timeout, args.name, args.output))
        return asyncio.run(_run(args.command, args.timeout, args.name))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"Adelaine BLE failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

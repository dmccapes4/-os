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
import base64
from pathlib import Path
import re
import subprocess
import sys
import time

SERVICE_UUID = "a1e10001-ade1-4000-8000-00000000ade1"
CMD_UUID = "a1e10002-ade1-4000-8000-00000000ade1"
STATUS_UUID = "a1e10003-ade1-4000-8000-00000000ade1"


async def _find_adelaine(timeout: float, name_hint: str):
    from bleak import BleakScanner

    return await BleakScanner.find_device_by_filter(
        lambda d, ad: (
            (d.name and name_hint.lower() in d.name.lower())
            or (SERVICE_UUID.lower() in {u.lower() for u in (ad.service_uuids or [])})
        ),
        timeout=min(timeout, 20.0),
    )


async def _prepare_gatt(address: str) -> None:
    """Work around BlueZ 5.66 returning a BR/EDR profile error after LE connects."""
    try:
        await asyncio.to_thread(
            subprocess.run,
            ["bluetoothctl", "connect", address],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass
    await asyncio.sleep(0.5)


async def _pull_image(timeout: float, name_hint: str, output: str | None) -> int:
    try:
        from bleak import BleakClient
    except ImportError:
        print("bleak is not installed.", file=sys.stderr)
        return 2

    print(f"Scanning for Adelaine BLE ({name_hint!r} / service {SERVICE_UUID})...")
    device = await _find_adelaine(timeout, name_hint)
    if device is None:
        print("Adelaine BLE peripheral not found.", file=sys.stderr)
        return 1

    notifications: list[bytes] = []

    def _on_status(_sender: int, data: bytearray) -> None:
        notifications.append(bytes(data))

    await _prepare_gatt(device.address)
    async with BleakClient(device, timeout=timeout) as client:
        await client.start_notify(STATUS_UUID, _on_status)

        async def command(command_text: str, prefix: str) -> str:
            start = len(notifications)
            try:
                await client.write_gatt_char(CMD_UUID, command_text.encode(), response=False)
            except Exception:
                await client.write_gatt_char(CMD_UUID, command_text.encode(), response=True)
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                for raw in notifications[start:]:
                    text = raw.decode("utf-8", errors="replace").strip()
                    if text.startswith(prefix) or text.startswith("err"):
                        return text
                await asyncio.sleep(0.05)
            raise TimeoutError(f"timed out waiting for {prefix}")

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

    await _prepare_gatt(device.address)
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


if __name__ == "__main__":
    raise SystemExit(main())

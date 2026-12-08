#!/usr/bin/env python3
"""Lightweight evdev -> uinput mapper so GPi Case 2W gamepad drives ddgr + w3m in xterm."""

from __future__ import annotations

import os
import signal
import sys
import time

import evdev
from evdev import UInput, ecodes as e


def find_gpi_gamepad() -> evdev.InputDevice | None:
    for path in evdev.list_devices():
        dev = evdev.InputDevice(path)
        name = (dev.name or "").lower()
        if "x-box" in name or "xbox" in name or (dev.info.vendor == 0x045E and dev.info.product == 0x028E):
            return dev
    return None


def emit_tap(ui: UInput, keycode: int) -> None:
    ui.write(e.EV_KEY, keycode, 1)
    ui.syn()
    time.sleep(0.02)
    ui.write(e.EV_KEY, keycode, 0)
    ui.syn()


def main() -> int:
    target_pid = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    dev = find_gpi_gamepad()
    if dev is None:
        return 0

    caps = {
        e.EV_KEY: [
            e.KEY_UP,
            e.KEY_DOWN,
            e.KEY_LEFT,
            e.KEY_RIGHT,
            e.KEY_ENTER,
            e.KEY_Q,
            e.KEY_1,
            e.KEY_2,
            e.KEY_3,
            e.KEY_4,
            e.KEY_N,
            e.KEY_P,
            e.KEY_B,
        ]
    }
    # GPi Case 2W Xbox360 evdev button codes:
    # BTN_EAST (305)=A -> Enter, BTN_SOUTH (304)=B -> q/back,
    # BTN_WEST (307)=Y -> '1', BTN_NORTH (308)=X -> '2', BTN_TL (310)=L -> '3', BTN_TR (311)=R -> '4',
    # BTN_START (315) -> 'n' (next page), BTN_SELECT (314) -> 'b' (back in w3m),
    # BTN_MODE (316) -> terminate xterm session & return to Launcher
    btn_map = {
        e.BTN_EAST: e.KEY_ENTER,
        e.BTN_SOUTH: e.KEY_Q,
        e.BTN_WEST: e.KEY_1,
        e.BTN_NORTH: e.KEY_2,
        e.BTN_TL: e.KEY_3,
        e.BTN_TR: e.KEY_4,
        e.BTN_START: e.KEY_N,
        e.BTN_SELECT: e.KEY_B,
    }

    with UInput(caps, name="gpi-xterm-keys") as ui:
        for event in dev.read_loop():
            if event.type == e.EV_KEY and event.value == 1:
                if event.code == e.BTN_MODE:
                    if target_pid > 0:
                        try:
                            os.kill(target_pid, signal.SIGTERM)
                        except OSError:
                            pass
                    return 0
                kc = btn_map.get(event.code)
                if kc is not None:
                    emit_tap(ui, kc)
            elif event.type == e.EV_ABS:
                if event.code == e.ABS_HAT0X:
                    if event.value < 0:
                        emit_tap(ui, e.KEY_LEFT)
                    elif event.value > 0:
                        emit_tap(ui, e.KEY_RIGHT)
                elif event.code == e.ABS_HAT0Y:
                    if event.value < 0:
                        emit_tap(ui, e.KEY_UP)
                    elif event.value > 0:
                        emit_tap(ui, e.KEY_DOWN)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

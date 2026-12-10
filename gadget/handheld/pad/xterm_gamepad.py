#!/usr/bin/env python3
"""Gamepad controller + On-Screen Keyboard / Retro Thumbwheel bridge for ddgr + w3m.

- Select (special button, 314) or short tap on Flag (316) opens the Keyboard Popup.
- Inside the popup, D-Pad navigates keys (or Select switches to Retro Thumbwheel),
  and Flag (316) enters the text into ddgr/w3m and drops the popup.
- Holding Flag (316) for >= 0.85s exits xterm back to the English App Launcher.
"""

from __future__ import annotations

import os
from pathlib import Path
import select
import signal
import sys
import time

import evdev
from evdev import UInput, ecodes as e

from osk_popup import (
    ABS_HAT0X,
    ABS_HAT0Y,
    EV_BTN_A,
    EV_BTN_B,
    EV_BTN_FLAG,
    EV_BTN_L,
    EV_BTN_R,
    EV_BTN_SELECT,
    EV_BTN_START,
    EV_BTN_X,
    EV_BTN_Y,
    get_fonts,
    run_popup_on_evdev,
)
from script_deck import EV_BTN_THUMBL, EV_BTN_THUMBR, run_script_deck_on_evdev
from script_makefile import DEFAULT_SCRIPTS_DIR, bound_make_command, sync_makefile

_SLOT_BY_EV: dict[int, str] = {
    EV_BTN_A: "A",
    EV_BTN_B: "B",
    EV_BTN_X: "X",
    EV_BTN_Y: "Y",
    EV_BTN_R: "R",
    EV_BTN_L: "L",
}

# US QWERTY ASCII -> (evdev keycode, shift_required)
_UNSHIFTED_MAP: dict[str, int] = {
    " ": e.KEY_SPACE,
    "0": e.KEY_0,
    "1": e.KEY_1,
    "2": e.KEY_2,
    "3": e.KEY_3,
    "4": e.KEY_4,
    "5": e.KEY_5,
    "6": e.KEY_6,
    "7": e.KEY_7,
    "8": e.KEY_8,
    "9": e.KEY_9,
    "-": e.KEY_MINUS,
    "=": e.KEY_EQUAL,
    "[": e.KEY_LEFTBRACE,
    "]": e.KEY_RIGHTBRACE,
    "\\": e.KEY_BACKSLASH,
    ";": e.KEY_SEMICOLON,
    "'": e.KEY_APOSTROPHE,
    "`": e.KEY_GRAVE,
    ",": e.KEY_COMMA,
    ".": e.KEY_DOT,
    "/": e.KEY_SLASH,
}

_SHIFTED_MAP: dict[str, int] = {
    "!": e.KEY_1,
    "@": e.KEY_2,
    "#": e.KEY_3,
    "$": e.KEY_4,
    "%": e.KEY_5,
    "^": e.KEY_6,
    "&": e.KEY_7,
    "*": e.KEY_8,
    "(": e.KEY_9,
    ")": e.KEY_0,
    "_": e.KEY_MINUS,
    "+": e.KEY_EQUAL,
    "{": e.KEY_LEFTBRACE,
    "}": e.KEY_RIGHTBRACE,
    "|": e.KEY_BACKSLASH,
    ":": e.KEY_SEMICOLON,
    '"': e.KEY_APOSTROPHE,
    "~": e.KEY_GRAVE,
    "<": e.KEY_COMMA,
    ">": e.KEY_DOT,
    "?": e.KEY_SLASH,
}

for _ch_ord in range(ord("a"), ord("z") + 1):
    _ch = chr(_ch_ord)
    _kc = getattr(e, f"KEY_{_ch.upper()}")
    _UNSHIFTED_MAP[_ch] = _kc
    _SHIFTED_MAP[_ch.upper()] = _kc


def char_to_keyspec(ch: str) -> tuple[int, bool] | None:
    if ch in _UNSHIFTED_MAP:
        return (_UNSHIFTED_MAP[ch], False)
    if ch in _SHIFTED_MAP:
        return (_SHIFTED_MAP[ch], True)
    return None


def all_uinput_keycodes() -> list[int]:
    codes = set(_UNSHIFTED_MAP.values()) | set(_SHIFTED_MAP.values())
    codes.update(
        {
            e.KEY_LEFTSHIFT,
            e.KEY_LEFTCTRL,
            e.KEY_ENTER,
            e.KEY_BACKSPACE,
            e.KEY_TAB,
            e.KEY_ESC,
            e.KEY_UP,
            e.KEY_DOWN,
            e.KEY_LEFT,
            e.KEY_RIGHT,
            e.KEY_PAGEUP,
            e.KEY_PAGEDOWN,
        }
    )
    return sorted(codes)


def find_gpi_gamepad() -> evdev.InputDevice | None:
    for path in evdev.list_devices():
        try:
            dev = evdev.InputDevice(path)
        except OSError:
            continue
        name = (dev.name or "").lower()
        if "x-box" in name or "xbox" in name or (dev.info.vendor == 0x045E and dev.info.product == 0x028E):
            return dev
    return None


def is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return True
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def is_w3m_active(root_pid: int) -> bool:
    """Return True if w3m is currently running as a descendant of xterm."""
    if root_pid <= 0:
        return False
    children_by_ppid: dict[int, list[tuple[int, str]]] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text(encoding="utf-8", errors="ignore")
            lparen = stat.find("(")
            rparen = stat.rfind(")")
            if lparen < 0 or rparen < 0:
                continue
            pid = int(stat[:lparen].strip())
            comm = stat[lparen + 1 : rparen]
            rest = stat[rparen + 2 :].split()
            ppid = int(rest[1])
            children_by_ppid.setdefault(ppid, []).append((pid, comm))
        except Exception:
            continue

    stack = [root_pid]
    seen: set[int] = set()
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        for cpid, comm in children_by_ppid.get(cur, ()):
            if comm == "w3m":
                return True
            stack.append(cpid)
    return False


def emit_tap(ui: UInput, keycode: int, shift: bool = False, ctrl: bool = False, hold_s: float = 0.010) -> None:
    if ctrl:
        ui.write(e.EV_KEY, e.KEY_LEFTCTRL, 1)
        ui.syn()
        time.sleep(0.005)
    if shift:
        ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 1)
        ui.syn()
        time.sleep(0.005)

    ui.write(e.EV_KEY, keycode, 1)
    ui.syn()
    time.sleep(hold_s)
    ui.write(e.EV_KEY, keycode, 0)
    ui.syn()

    if shift:
        time.sleep(0.004)
        ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 0)
        ui.syn()
    if ctrl:
        time.sleep(0.004)
        ui.write(e.EV_KEY, e.KEY_LEFTCTRL, 0)
        ui.syn()
    time.sleep(0.008)


def emit_ctrl_u(ui: UInput) -> None:
    ui.write(e.EV_KEY, e.KEY_LEFTCTRL, 1)
    ui.syn()
    time.sleep(0.006)
    ui.write(e.EV_KEY, e.KEY_U, 1)
    ui.syn()
    time.sleep(0.010)
    ui.write(e.EV_KEY, e.KEY_U, 0)
    ui.syn()
    time.sleep(0.006)
    ui.write(e.EV_KEY, e.KEY_LEFTCTRL, 0)
    ui.syn()
    time.sleep(0.012)


def emit_text(ui: UInput, text: str, clear_line: bool = True, press_enter: bool = True) -> None:
    if clear_line:
        emit_ctrl_u(ui)
    for ch in text:
        spec = char_to_keyspec(ch)
        if spec is None:
            continue
        kc, needs_shift = spec
        emit_tap(ui, kc, shift=needs_shift)
    if press_enter:
        time.sleep(0.010)
        emit_tap(ui, e.KEY_ENTER)


def terminate_target(target_pid: int) -> None:
    if target_pid > 0:
        try:
            os.kill(target_pid, signal.SIGTERM)
        except OSError:
            pass


def main() -> int:
    shell_mode = "--shell" in sys.argv[1:]
    pos_args = [a for a in sys.argv[1:] if not a.startswith("-")]
    target_pid = int(pos_args[0]) if pos_args else 0
    dev = find_gpi_gamepad()
    if dev is None:
        return 0

    shell_hist = Path.home() / ".local/share/gpi-reader/shell_history.json"
    ddgr_hist = Path("/var/lib/gpi-reader/ddgr_history.json")
    if shell_mode:
        try:
            sync_makefile(DEFAULT_SCRIPTS_DIR)
        except Exception:
            pass

    # Pre-warm Pygame fonts so popup opens in ~45 ms on Pi Zero 2 W
    try:
        get_fonts()
    except Exception:
        pass

    preferred_mode = "grid"
    debounce_until = 0.0
    flag_down_at: float | None = None
    hat_x = 0
    hat_y = 0
    hat_repeat_at = 0.0
    turbo_code = 0
    turbo_hits: list[float] = []
    pending_slot: tuple[str, float] | None = None

    def run_bound_slot(ui: UInput, slot: str) -> None:
        cmd = bound_make_command(slot, DEFAULT_SCRIPTS_DIR)
        if cmd:
            time.sleep(0.03)
            emit_text(ui, cmd, clear_line=True, press_enter=True)

    def summon_popup(ui: UInput, prefix_slash: bool = False) -> bool:
        """Open keyboard/wheel popup; return True if user requested full app exit."""
        nonlocal preferred_mode, debounce_until, flag_down_at, hat_x, hat_y, pending_slot
        flag_down_at = None
        hat_x = 0
        hat_y = 0
        pending_slot = None
        turbo_hits.clear()
        in_w3m_before = (not shell_mode) and is_w3m_active(target_pid)
        if prefix_slash and in_w3m_before:
            emit_tap(ui, e.KEY_SLASH)
            time.sleep(0.03)

        res = run_popup_on_evdev(
            dev,
            initial_mode=preferred_mode,
            history_path=shell_hist if shell_mode else ddgr_hist,
        )
        preferred_mode = res.mode
        debounce_until = time.monotonic() + 0.28

        if res.exit_app:
            terminate_target(target_pid)
            return True

        if res.submitted and res.text.strip():
            # Let Openbox settle focus back onto xterm after popup window unmaps
            time.sleep(0.055)
            if shell_mode:
                emit_text(ui, res.text, clear_line=False, press_enter=True)
            else:
                in_w3m_now = is_w3m_active(target_pid)
                emit_text(ui, res.text.strip(), clear_line=not in_w3m_now, press_enter=True)
        return False

    def summon_script_deck(ui: UInput) -> bool:
        """Open RetroFlag Script Deck over xterm; return True if exiting terminal."""
        nonlocal debounce_until, flag_down_at, hat_x, hat_y, pending_slot
        flag_down_at = None
        hat_x = 0
        hat_y = 0
        pending_slot = None
        turbo_hits.clear()

        deck_res = run_script_deck_on_evdev(dev, DEFAULT_SCRIPTS_DIR)
        debounce_until = time.monotonic() + 0.28

        if deck_res.exit_app:
            terminate_target(target_pid)
            return True
        if deck_res.open_keyboard:
            return summon_popup(ui)
        if deck_res.run_slot:
            time.sleep(0.055)
            run_bound_slot(ui, deck_res.run_slot)
        return False

    caps = {e.EV_KEY: all_uinput_keycodes()}
    with UInput(caps, name="gpi-xterm-keys") as ui:
        while is_pid_alive(target_pid):
            now = time.monotonic()
            if flag_down_at is not None and (now - flag_down_at) >= 0.85:
                terminate_target(target_pid)
                return 0

            if (hat_x != 0 or hat_y != 0) and now >= hat_repeat_at:
                if hat_x < 0:
                    emit_tap(ui, e.KEY_LEFT)
                elif hat_x > 0:
                    emit_tap(ui, e.KEY_RIGHT)
                if hat_y < 0:
                    emit_tap(ui, e.KEY_UP)
                elif hat_y > 0:
                    emit_tap(ui, e.KEY_DOWN)
                hat_repeat_at = now + 0.095

            if pending_slot is not None and now >= pending_slot[1]:
                slot_to_run = pending_slot[0]
                pending_slot = None
                turbo_hits.clear()
                run_bound_slot(ui, slot_to_run)

            if pending_slot is not None:
                timeout = 0.025
            elif hat_x != 0 or hat_y != 0 or flag_down_at is not None:
                timeout = 0.04
            else:
                timeout = 0.25
            rlist, _, _ = select.select([dev.fd], [], [], timeout)
            if not rlist:
                continue

            for ev in dev.read():
                now = time.monotonic()
                if now < debounce_until:
                    continue

                if ev.type == e.EV_ABS:
                    if ev.code == ABS_HAT0X:
                        nx = -1 if ev.value < 0 else (1 if ev.value > 0 else 0)
                        if nx != hat_x:
                            hat_x = nx
                            if nx < 0:
                                emit_tap(ui, e.KEY_LEFT)
                                hat_repeat_at = now + 0.25
                            elif nx > 0:
                                emit_tap(ui, e.KEY_RIGHT)
                                hat_repeat_at = now + 0.25
                    elif ev.code == ABS_HAT0Y:
                        ny = -1 if ev.value < 0 else (1 if ev.value > 0 else 0)
                        if ny != hat_y:
                            hat_y = ny
                            if ny < 0:
                                emit_tap(ui, e.KEY_UP)
                                hat_repeat_at = now + 0.24
                            elif ny > 0:
                                emit_tap(ui, e.KEY_DOWN)
                                hat_repeat_at = now + 0.24

                elif ev.type == e.EV_KEY:
                    if ev.code == EV_BTN_FLAG:
                        if ev.value == 1:
                            flag_down_at = now
                        elif ev.value == 0 and flag_down_at is not None:
                            held = now - flag_down_at
                            flag_down_at = None
                            if held >= 0.85:
                                terminate_target(target_pid)
                                return 0
                            if shell_mode:
                                if summon_script_deck(ui):
                                    return 0
                            else:
                                if summon_popup(ui):
                                    return 0
                        continue

                    if shell_mode:
                        # Star / Turbo MCU button: direct 317/318 if emitted, or Star+Button rapid turbo burst
                        if ev.code in (EV_BTN_THUMBL, EV_BTN_THUMBR) and ev.value == 1:
                            if summon_popup(ui):
                                return 0
                            continue

                        if ev.code in _SLOT_BY_EV:
                            slot = _SLOT_BY_EV[ev.code]
                            if ev.value == 1:
                                if turbo_code != ev.code or (turbo_hits and (now - turbo_hits[-1]) > 0.125):
                                    turbo_code = ev.code
                                    turbo_hits = [now]
                                else:
                                    pending_slot = None
                                    turbo_hits.append(now)
                                if len(turbo_hits) >= 3:
                                    turbo_hits.clear()
                                    pending_slot = None
                                    if summon_popup(ui):
                                        return 0
                            elif ev.value == 0 and len(turbo_hits) == 1 and turbo_code == ev.code:
                                pending_slot = (slot, now + 0.095)
                            continue

                        if ev.value != 1:
                            continue

                        if ev.code == EV_BTN_SELECT:
                            emit_tap(ui, e.KEY_C, ctrl=True)
                        elif ev.code == EV_BTN_START:
                            emit_tap(ui, e.KEY_ENTER)
                        continue

                    if ev.value != 1:
                        continue

                    if ev.code == EV_BTN_SELECT:
                        if summon_popup(ui):
                            return 0
                        continue

                    w3m = is_w3m_active(target_pid)
                    if w3m:
                        if ev.code == EV_BTN_A:
                            emit_tap(ui, e.KEY_ENTER)
                        elif ev.code == EV_BTN_B:
                            emit_tap(ui, e.KEY_Q)
                        elif ev.code == EV_BTN_Y:
                            emit_tap(ui, e.KEY_B, shift=True)
                        elif ev.code == EV_BTN_X:
                            if summon_popup(ui, prefix_slash=True):
                                return 0
                        elif ev.code == EV_BTN_L:
                            emit_tap(ui, e.KEY_PAGEUP)
                        elif ev.code == EV_BTN_R or ev.code == EV_BTN_START:
                            emit_tap(ui, e.KEY_PAGEDOWN)
                    else:
                        if ev.code == EV_BTN_A:
                            emit_tap(ui, e.KEY_ENTER)
                        elif ev.code == EV_BTN_B:
                            emit_text(ui, "q", clear_line=True, press_enter=True)
                        elif ev.code == EV_BTN_Y:
                            emit_text(ui, "1", clear_line=True, press_enter=True)
                        elif ev.code == EV_BTN_X:
                            emit_text(ui, "2", clear_line=True, press_enter=True)
                        elif ev.code == EV_BTN_L:
                            emit_text(ui, "3", clear_line=True, press_enter=True)
                        elif ev.code == EV_BTN_R:
                            emit_text(ui, "4", clear_line=True, press_enter=True)
                        elif ev.code == EV_BTN_START:
                            emit_text(ui, "n", clear_line=True, press_enter=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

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
import traceback

import evdev
from evdev import UInput, ecodes as e

from clipboard_io import (
    get_tmux_state,
    read_clipboard,
    tmux_cancel_copy_mode,
    tmux_copy_and_paste_active,
    tmux_copy_current_line,
    tmux_jump_line_edge,
    tmux_move_copy_cursor,
    tmux_paste_text,
    tmux_scroll_down,
    tmux_scroll_up,
    tmux_toggle_mark_or_copy,
)
from osk_popup import (
    ABS_HAT0X,
    ABS_HAT0Y,
    DEFAULT_QUICK_TOKENS,
    EV_BTN_A,
    EV_BTN_B,
    EV_BTN_FLAG,
    EV_BTN_L,
    EV_BTN_R,
    EV_BTN_SELECT,
    EV_BTN_START,
    EV_BTN_X,
    EV_BTN_Y,
    SHELL_QUICK_TOKENS,
    close_popup_window,
    get_fonts,
    run_popup_on_evdev,
)
from script_deck import EV_BTN_THUMBL, EV_BTN_THUMBR, run_script_deck_on_evdev
from script_makefile import DEFAULT_SCRIPTS_DIR, bound_make_command, sync_makefile

try:
    from radio_deck import run_radio_deck_on_evdev
except ImportError:  # pragma: no cover - older installs without radio_deck.py
    run_radio_deck_on_evdev = None  # type: ignore[assignment]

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
    "\n": e.KEY_ENTER,
    "\t": e.KEY_TAB,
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


_SHELL_COMMS = {"bash", "sh", "dash", "zsh", "ash", "fish"}


def shell_foreground_state(root_pid: int) -> tuple[bool, bool]:
    """Return (shell_idle, in_qwen_chat) for active tmux pane or xterm descendants."""
    tmux_st = get_tmux_state()
    walk_root = tmux_st.pane_pid if (tmux_st.active and tmux_st.pane_pid > 0) else root_pid
    if walk_root <= 0:
        return (True, False)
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

    descendants: list[tuple[int, str]] = []
    stack = [walk_root]
    seen: set[int] = set()
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        for cpid, comm in children_by_ppid.get(cur, ()):
            descendants.append((cpid, comm))
            stack.append(cpid)

    if not descendants:
        return (True, False)

    in_qwen_chat = False
    for dpid, _comm in descendants:
        try:
            cmdline = Path(f"/proc/{dpid}/cmdline").read_bytes().decode("utf-8", errors="ignore")
            if "qwen_chat" in cmdline:
                in_qwen_chat = True
                break
        except Exception:
            continue

    leaves = [(dpid, comm) for dpid, comm in descendants if not children_by_ppid.get(dpid)]
    shell_idle = all(comm in _SHELL_COMMS for _dpid, comm in leaves) if leaves else True
    return (shell_idle, in_qwen_chat)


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
    tui_mode = "--tui" in sys.argv[1:]
    shell_mode = "--shell" in sys.argv[1:] or tui_mode
    pos_args = [a for a in sys.argv[1:] if not a.startswith("-")]
    target_pid = int(pos_args[0]) if pos_args else 0
    dev = find_gpi_gamepad()
    if dev is None:
        return 0

    shell_hist = Path.home() / ".local/share/gpi-reader/shell_history.json"
    ddgr_hist = Path("/var/lib/gpi-reader/ddgr_history.json")

    # Pre-warm Pygame fonts so popup opens in ~45 ms on Pi Zero 2 W
    if not shell_mode:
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
    scroll_dir = 0
    scroll_repeat_at = 0.0

    def move_dpad_step(ui: UInput, dx: int, dy: int) -> None:
        if shell_mode and not tui_mode and tmux_move_copy_cursor(dx, dy):
            return
        if dx < 0:
            emit_tap(ui, e.KEY_LEFT)
        elif dx > 0:
            emit_tap(ui, e.KEY_RIGHT)
        if dy < 0:
            emit_tap(ui, e.KEY_UP)
        elif dy > 0:
            emit_tap(ui, e.KEY_DOWN)

    def do_scroll(ui: UInput, direction: int) -> None:
        if direction < 0:
            if not tmux_scroll_up():
                emit_tap(ui, e.KEY_PAGEUP, shift=True)
        elif direction > 0:
            if not tmux_scroll_down():
                emit_tap(ui, e.KEY_PAGEDOWN, shift=True)

    def paste_into_terminal(ui: UInput, text: str, press_enter: bool = False) -> None:
        if not text:
            return
        if not tui_mode and tmux_paste_text(text):
            if press_enter:
                time.sleep(0.025)
                emit_tap(ui, e.KEY_ENTER)
        else:
            emit_text(ui, text, clear_line=False, press_enter=press_enter)

    def bound_target(slot: str) -> str:
        _entries, bindings = sync_makefile(DEFAULT_SCRIPTS_DIR)
        return (bindings.get(slot) or "").strip()

    def summon_radio_deck(ui: UInput) -> bool:
        """Open Adelaine radio sub-binding list; return True if exiting terminal."""
        nonlocal debounce_until, flag_down_at, hat_x, hat_y, scroll_dir
        flag_down_at = None
        hat_x = 0
        hat_y = 0
        scroll_dir = 0
        if run_radio_deck_on_evdev is None:
            # Fallback: CLI sub-binding map via make target / adelaine.sh radio.
            debounce_until = time.monotonic() + 0.28
            time.sleep(0.03)
            emit_text(ui, "make -s -C /scripts adelaine_radio", clear_line=True, press_enter=True)
            return False
        try:
            radio_res = run_radio_deck_on_evdev(dev)
        except Exception:
            traceback.print_exc()
            close_popup_window()
            debounce_until = time.monotonic() + 0.28
            time.sleep(0.03)
            emit_text(ui, "make -s -C /scripts adelaine_radio", clear_line=True, press_enter=True)
            return False
        debounce_until = time.monotonic() + 0.28
        if radio_res.exit_app:
            terminate_target(target_pid)
            return True
        if radio_res.last_status:
            time.sleep(0.055)
            # Echo last radio status into the shell for the operator log.
            paste_into_terminal(ui, f"# adelaine radio: {radio_res.last_status}", press_enter=True)
        return False

    def run_bound_slot(ui: UInput, slot: str) -> None:
        shell_idle, _in_chat = shell_foreground_state(target_pid)
        if not shell_idle:
            return
        target = bound_target(slot)
        if target == "adelaine_radio":
            summon_radio_deck(ui)
            return
        cmd = bound_make_command(slot, DEFAULT_SCRIPTS_DIR)
        if cmd:
            time.sleep(0.03)
            emit_text(ui, cmd, clear_line=True, press_enter=True)

    def summon_popup(ui: UInput, prefix_slash: bool = False) -> bool:
        """Open keyboard/wheel popup; return True if user requested full app exit."""
        nonlocal preferred_mode, debounce_until, flag_down_at, hat_x, hat_y, scroll_dir
        flag_down_at = None
        hat_x = 0
        hat_y = 0
        scroll_dir = 0
        if shell_mode and not tui_mode:
            tmux_cancel_copy_mode(clear_selection_first=False)
            emit_tap(ui, e.KEY_L, ctrl=True)
            time.sleep(0.05)
        in_w3m_before = (not shell_mode) and is_w3m_active(target_pid)
        if prefix_slash and in_w3m_before:
            emit_tap(ui, e.KEY_SLASH)
            time.sleep(0.03)

        try:
            if shell_mode:
                from terminal_popup import run_terminal_popup
                res = run_terminal_popup(dev)
            else:
                res = run_popup_on_evdev(
                    dev,
                    initial_mode=preferred_mode,
                    history_path=shell_hist if shell_mode else ddgr_hist,
                    quick_tokens=SHELL_QUICK_TOKENS if shell_mode else DEFAULT_QUICK_TOKENS,
                    record_history=not shell_mode,
                )
        except Exception:
            traceback.print_exc()
            close_popup_window()
            debounce_until = time.monotonic() + 0.28
            return False

        preferred_mode = res.mode
        debounce_until = time.monotonic() + 0.28

        if res.exit_app:
            terminate_target(target_pid)
            return True

        if res.submitted:
            # Let Openbox settle focus back onto xterm after popup window unmaps
            time.sleep(0.055)
            if getattr(res, "special", None) == "Tab":
                emit_tap(ui, e.KEY_TAB)
            elif getattr(res, "special", None) == "Ctrl+C":
                emit_tap(ui, e.KEY_C, ctrl=True)
            elif not res.text:
                emit_tap(ui, e.KEY_ENTER)
            elif shell_mode and res.text.strip() == "^C":
                emit_tap(ui, e.KEY_C, ctrl=True)
            elif shell_mode:
                paste_into_terminal(ui, res.text, press_enter=True)
            else:
                in_w3m_now = is_w3m_active(target_pid)
                emit_text(ui, res.text.strip(), clear_line=not in_w3m_now, press_enter=True)
        return False

    def summon_script_deck(ui: UInput) -> bool:
        nonlocal debounce_until, flag_down_at, hat_x, hat_y, scroll_dir
        flag_down_at = None
        hat_x = hat_y = scroll_dir = 0
        from make_menu import choose_target
        target = choose_target(dev)
        debounce_until = time.monotonic() + .28
        if target:
            subprocess.run(['/opt/gpi-pad/utility_session.sh', target], check=False)
            # Discard the button events handled by the utility's own input bridge.
            try:
                while list(dev.read()):
                    pass
            except BlockingIOError:
                pass
        return False

    caps = {e.EV_KEY: all_uinput_keycodes()}
    with UInput(caps, name="gpi-xterm-keys") as ui:
        while is_pid_alive(target_pid):
            now = time.monotonic()
            if flag_down_at is not None and (now - flag_down_at) >= 0.85:
                terminate_target(target_pid)
                return 0

            if (hat_x != 0 or hat_y != 0) and now >= hat_repeat_at:
                move_dpad_step(ui, hat_x, hat_y)
                hat_repeat_at = now + 0.085

            if shell_mode and scroll_dir != 0 and now >= scroll_repeat_at:
                do_scroll(ui, scroll_dir)
                scroll_repeat_at = now + 0.14

            timeout = (
                0.04
                if (hat_x != 0 or hat_y != 0 or flag_down_at is not None or scroll_dir != 0)
                else 0.25
            )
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
                            if nx != 0:
                                move_dpad_step(ui, nx, 0)
                                hat_repeat_at = now + 0.24
                    elif ev.code == ABS_HAT0Y:
                        ny = -1 if ev.value < 0 else (1 if ev.value > 0 else 0)
                        if ny != hat_y:
                            hat_y = ny
                            if ny != 0:
                                move_dpad_step(ui, 0, ny)
                                hat_repeat_at = now + 0.22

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
                            if tui_mode:
                                emit_tap(ui, e.KEY_ESC)
                            elif shell_mode:
                                if summon_script_deck(ui):
                                    return 0
                            else:
                                if summon_popup(ui):
                                    return 0
                        continue

                    if shell_mode and not tui_mode and ev.code in (EV_BTN_L, EV_BTN_R):
                        # L/R are scroll only — Adelaine Radio lives in Script Deck / System menu.
                        if ev.value == 1:
                            scroll_dir = -1 if ev.code == EV_BTN_L else 1
                            do_scroll(ui, scroll_dir)
                            scroll_repeat_at = now + 0.28
                        elif ev.value == 0:
                            if (ev.code == EV_BTN_L and scroll_dir < 0) or (ev.code == EV_BTN_R and scroll_dir > 0):
                                scroll_dir = 0
                        continue

                    if ev.value != 1:
                        continue

                    # Dedicated Keyboard button (Select = 314): never overloaded anywhere.
                    if ev.code == EV_BTN_SELECT:
                        if summon_popup(ui):
                            return 0
                        continue

                    if shell_mode and ev.code == EV_BTN_START:
                        if not tui_mode:
                            tmux_cancel_copy_mode(clear_selection_first=False)
                        emit_tap(ui, e.KEY_ENTER)
                        continue

                    if tui_mode:
                        # Native ncurses navigation: no shell bindings or tmux interception.
                        key = {EV_BTN_A:e.KEY_ENTER, EV_BTN_START:e.KEY_ENTER,
                               EV_BTN_B:e.KEY_ESC, EV_BTN_Y:e.KEY_TAB,
                               EV_BTN_L:e.KEY_TAB, EV_BTN_R:e.KEY_TAB}.get(ev.code)
                        if key is not None:
                            emit_tap(ui, key, shift=ev.code == EV_BTN_L)
                        elif ev.code == EV_BTN_X:
                            paste_into_terminal(ui, read_clipboard())
                        continue

                    if shell_mode:
                        if ev.code in (EV_BTN_THUMBL, EV_BTN_THUMBR):
                            if summon_popup(ui):
                                return 0
                            continue

                        tmux_st = get_tmux_state()
                        if tmux_st.active and tmux_st.in_copy_mode:
                            if ev.code == EV_BTN_A:
                                tmux_toggle_mark_or_copy()
                            elif ev.code == EV_BTN_X:
                                tmux_copy_and_paste_active()
                            elif ev.code == EV_BTN_Y:
                                tmux_copy_current_line()
                            elif ev.code == EV_BTN_START:
                                tmux_jump_line_edge()
                            elif ev.code == EV_BTN_B:
                                tmux_cancel_copy_mode(clear_selection_first=True)
                            continue

                        if ev.code == EV_BTN_START:
                            emit_tap(ui, e.KEY_ENTER)
                            continue

                        if ev.code == EV_BTN_X:
                            paste_into_terminal(ui, read_clipboard(), press_enter=False)
                            continue

                        if ev.code == EV_BTN_A:
                            emit_tap(ui, e.KEY_ENTER)
                        elif ev.code == EV_BTN_B:
                            emit_tap(ui, e.KEY_C, ctrl=True)
                        elif ev.code == EV_BTN_Y:
                            summon_script_deck(ui)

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

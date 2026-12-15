#!/usr/bin/python3
"""Krotoa portrait touch keyboard + Hotspot toggle + Black Mode + Power + 1-turn Qwen Chat."""
from __future__ import annotations

import ctypes as C
from dataclasses import dataclass
import json
import os
from pathlib import Path
import select
import struct
import subprocess
import sys
import threading
import time
from typing import Callable
sys.path.insert(0, "/usr/local/lib/fleet")
from make_targets import targets as make_targets

WIDTH, HEIGHT = 720, 564

CHAR_KEYMAP: dict[str, tuple[str, bool]] = {
    **{chr(c): (chr(c), False) for c in range(ord("a"), ord("z") + 1)},
    **{chr(c): (chr(c).lower(), True) for c in range(ord("A"), ord("Z") + 1)},
    **{chr(c): (chr(c), False) for c in range(ord("0"), ord("9") + 1)},
    " ": ("space", False),
    "`": ("grave", False),
    "-": ("minus", False),
    "=": ("equal", False),
    "[": ("bracketleft", False),
    "]": ("bracketright", False),
    "\\": ("backslash", False),
    ";": ("semicolon", False),
    "'": ("apostrophe", False),
    ",": ("comma", False),
    ".": ("period", False),
    "/": ("slash", False),
    "~": ("grave", True),
    "!": ("1", True),
    "@": ("2", True),
    "#": ("3", True),
    "$": ("4", True),
    "%": ("5", True),
    "^": ("6", True),
    "&": ("7", True),
    "*": ("8", True),
    "(": ("9", True),
    ")": ("0", True),
    "_": ("minus", True),
    "+": ("equal", True),
    "{": ("bracketleft", True),
    "}": ("bracketright", True),
    "|": ("backslash", True),
    ":": ("semicolon", True),
    '"': ("apostrophe", True),
    "<": ("comma", True),
    ">": ("period", True),
    "?": ("slash", True),
}

SPECIAL_KEYSYMS = [
    "Shift_L", "Control_L", "Alt_L",
    "Return", "BackSpace", "Tab", "Escape",
    "Up", "Down", "Left", "Right",
    "Prior", "Next", "Home", "End", "Delete",
]


@dataclass(frozen=True)
class KeyButton:
    label: str
    action: str
    rect: tuple[int, int, int, int]
    style: str = "key"

    def contains(self, x: float, y: float) -> bool:
        lx, ly, w, h = self.rect
        return lx <= x < lx + w and ly <= y < ly + h


class X11Controller:
    """Manages xterm focus/geometry and emits XTest keystrokes without stealing focus."""

    def __init__(self, target_pid: int) -> None:
        self.target_pid = target_pid
        self.x = C.CDLL("libX11.so.6")
        self.xt = C.CDLL("libXtst.so.6")
        sigs = {
            "XOpenDisplay": ([C.c_char_p], C.c_void_p),
            "XDefaultRootWindow": ([C.c_void_p], C.c_ulong),
            "XInternAtom": ([C.c_void_p, C.c_char_p, C.c_int], C.c_ulong),
            "XGetWindowProperty": (
                [
                    C.c_void_p, C.c_ulong, C.c_ulong, C.c_long, C.c_long,
                    C.c_int, C.c_ulong, C.POINTER(C.c_ulong), C.POINTER(C.c_int),
                    C.POINTER(C.c_ulong), C.POINTER(C.c_ulong), C.POINTER(C.c_void_p),
                ],
                C.c_int,
            ),
            "XSetInputFocus": ([C.c_void_p, C.c_ulong, C.c_int, C.c_ulong], C.c_int),
            "XRaiseWindow": ([C.c_void_p, C.c_ulong], C.c_int),
            "XMoveResizeWindow": ([C.c_void_p, C.c_ulong, C.c_int, C.c_int, C.c_uint, C.c_uint], C.c_int),
            "XStringToKeysym": ([C.c_char_p], C.c_ulong),
            "XKeysymToKeycode": ([C.c_void_p, C.c_ulong], C.c_uint),
            "XFlush": ([C.c_void_p], C.c_int),
            "XFree": ([C.c_void_p], C.c_int),
            "XCloseDisplay": ([C.c_void_p], C.c_int),
        }
        for name, (argtypes, restype) in sigs.items():
            fn = getattr(self.x, name)
            fn.argtypes, fn.restype = argtypes, restype
        self.xt.XTestFakeKeyEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
        self.xt.XTestFakeKeyEvent.restype = C.c_int

        self.display = self.x.XOpenDisplay(None)
        if not self.display:
            raise RuntimeError("Unable to open X11 display")
        self.root = self.x.XDefaultRootWindow(self.display)

        needed_syms = {sym for sym, _ in CHAR_KEYMAP.values()} | set(SPECIAL_KEYSYMS)
        self.keycodes: dict[str, int] = {}
        for sym in needed_syms:
            ks = self.x.XStringToKeysym(sym.encode("ascii"))
            kc = self.x.XKeysymToKeycode(self.display, ks) if ks else 0
            if not kc:
                raise RuntimeError(f"Unmapped X11 keysym: {sym}")
            self.keycodes[sym] = kc

    def _prop32(self, win: int, atom_name: str) -> list[int]:
        atom = self.x.XInternAtom(self.display, atom_name.encode(), 0)
        actual, count, rem = C.c_ulong(), C.c_ulong(), C.c_ulong()
        form, data = C.c_int(), C.c_void_p()
        rc = self.x.XGetWindowProperty(
            self.display, win, atom, 0, 4096, 0, 0,
            C.byref(actual), C.byref(form), C.byref(count), C.byref(rem), C.byref(data),
        )
        try:
            if rc or form.value != 32 or not data.value:
                return []
            arr = C.cast(data, C.POINTER(C.c_ulong))
            return [arr[i] for i in range(count.value)]
        finally:
            if data.value:
                self.x.XFree(data)

    def find_xterm_window(self) -> int | None:
        for win in self._prop32(self.root, "_NET_CLIENT_LIST"):
            if self._prop32(win, "_NET_WM_PID") == [self.target_pid]:
                return win
        return None

    def fit_xterm(self, width: int, height: int) -> bool:
        win = self.find_xterm_window()
        if win is None:
            return False
        self.x.XMoveResizeWindow(self.display, win, 0, 0, width, height)
        self.x.XRaiseWindow(self.display, win)
        self.x.XSetInputFocus(self.display, win, 2, 0)
        self.x.XFlush(self.display)
        return True

    def focus_xterm(self) -> bool:
        win = self.find_xterm_window()
        if win is None:
            return False
        self.x.XSetInputFocus(self.display, win, 2, 0)
        self.x.XFlush(self.display)
        return True

    def keep_panel_unfocused(self, panel_win: int) -> None:
        class WMHints(C.Structure):
            _fields_ = [
                ("flags", C.c_long), ("input", C.c_int), ("initial_state", C.c_int),
                ("icon_pixmap", C.c_ulong), ("icon_window", C.c_ulong),
                ("icon_x", C.c_int), ("icon_y", C.c_int),
                ("icon_mask", C.c_ulong), ("window_group", C.c_ulong),
            ]

        self.x.XGetWMHints.argtypes = [C.c_void_p, C.c_ulong]
        self.x.XGetWMHints.restype = C.POINTER(WMHints)
        self.x.XSetWMHints.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(WMHints)]
        self.x.XSetWMHints.restype = C.c_int
        hints = self.x.XGetWMHints(self.display, panel_win)
        val = hints.contents if hints else WMHints()
        val.flags |= 1
        val.input = 0
        self.x.XSetWMHints(self.display, panel_win, C.byref(val))
        if hints:
            self.x.XFree(hints)
        take_focus = self.x.XInternAtom(self.display, b"WM_TAKE_FOCUS", 0)
        protos = [p for p in self._prop32(panel_win, "WM_PROTOCOLS") if p != take_focus]
        self.x.XSetWMProtocols.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(C.c_ulong), C.c_int]
        self.x.XSetWMProtocols.restype = C.c_int
        arr = (C.c_ulong * len(protos))(*protos)
        self.x.XSetWMProtocols(self.display, panel_win, arr, len(protos))
        self.x.XFlush(self.display)

    def send_key(self, sym: str, *, shift: bool = False, ctrl: bool = False, alt: bool = False) -> None:
        if not self.focus_xterm():
            return
        mods = []
        if ctrl:
            mods.append(self.keycodes["Control_L"])
        if alt:
            mods.append(self.keycodes["Alt_L"])
        if shift:
            mods.append(self.keycodes["Shift_L"])
        kc = self.keycodes[sym]
        for m in mods:
            self.xt.XTestFakeKeyEvent(self.display, m, 1, 0)
        self.xt.XTestFakeKeyEvent(self.display, kc, 1, 0)
        self.xt.XTestFakeKeyEvent(self.display, kc, 0, 0)
        for m in reversed(mods):
            self.xt.XTestFakeKeyEvent(self.display, m, 0, 0)
        self.x.XFlush(self.display)

    def send_char(self, ch: str, *, ctrl: bool = False, alt: bool = False) -> None:
        sym, need_shift = CHAR_KEYMAP[ch]
        self.send_key(sym, shift=need_shift, ctrl=ctrl, alt=alt)

    def send_string(self, text: str) -> None:
        for ch in text:
            if ch == "\n":
                self.send_key("Return")
            elif ch in CHAR_KEYMAP:
                self.send_char(ch)
            time.sleep(0.008)


def is_qwen_running_under(xterm_pid: int) -> bool:
    """Return True if qwen-chat is already running inside the xterm process tree."""
    frontier = [xterm_pid]
    seen = set()
    while frontier:
        pid = frontier.pop()
        if pid in seen:
            continue
        seen.add(pid)
        try:
            cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", errors="replace")
            if "qwen-chat" in cmdline:
                return True
            for child_file in Path(f"/proc/{pid}/task").glob("*/children"):
                for tok in child_file.read_text().split():
                    frontier.append(int(tok))
        except OSError:
            continue
    return False


def trigger_qwen(xctl: X11Controller, xterm_pid: int) -> None:
    """Launch qwen-chat in xterm (or send Return if already running)."""
    if is_qwen_running_under(xterm_pid):
        xctl.send_key("Return")
    else:
        xctl.send_char("u", ctrl=True)
        xctl.send_string("qwen-chat\n")


# Linux input_event (64-bit: timeval sec/usec + u16 type + u16 code + s32 value)
_EVDEV_STRUCT = struct.Struct("llHHi")
_EV_KEY = 1
_META_KEYS = {125, 126}  # KEY_LEFTMETA (Win/Cmd next to Fn), KEY_RIGHTMETA
_OTHER_MODS = {29, 97, 42, 54, 56, 100}  # Ctrl, Shift, Alt
# Direct Qwen triggers from Grafo Fn layer (Fn+Home=172, Fn+Search=217, Fn+Kbd=374) + F13=183 (grafo_v2 bare Fn)
_DIRECT_QWEN_KEYS = {172, 183, 217, 374}
_WATCH_CAP_BITS = _META_KEYS | _DIRECT_QWEN_KEYS | {16}  # KEY_Q = 16


def _evdev_has_hotkey_caps(sys_ev: Path) -> bool:
    try:
        name = (sys_ev / "device" / "name").read_text(errors="replace").strip().lower()
        if any(skip in name for skip in ("touchscreen", "mouse", "pwrkey", "resin", "gpio-keys")):
            return False
        words = (sys_ev / "device" / "capabilities" / "key").read_text().strip().split()
        mask = 0
        for w in words:
            mask = (mask << 64) | int(w, 16)
        return any((mask >> bit) & 1 for bit in _WATCH_CAP_BITS)
    except Exception:
        return False


def start_evdev_qwen_hotkey_watcher(on_trigger: Callable[[], None]) -> None:
    """Watch BLE/USB keyboards (e.g. Grafo) for Fn hotkeys or standalone Win/Cmd tap -> Qwen Chat."""

    def _worker() -> None:
        fds: dict[int, Path] = {}
        last_scan = 0.0
        last_fire = 0.0
        meta_down_at: float | None = None
        meta_chorded = False
        held_other_mods: set[int] = set()

        def fire() -> None:
            nonlocal last_fire
            now = time.monotonic()
            if now - last_fire >= 0.35:
                last_fire = now
                on_trigger()

        while True:
            now = time.monotonic()
            if now - last_scan >= 1.2:
                last_scan = now
                open_paths = set(fds.values())
                for sys_ev in Path("/sys/class/input").glob("event*"):
                    dev_node = Path("/dev/input") / sys_ev.name
                    if dev_node in open_paths or not _evdev_has_hotkey_caps(sys_ev):
                        continue
                    try:
                        fd = os.open(str(dev_node), os.O_RDONLY | os.O_NONBLOCK)
                        fds[fd] = dev_node
                    except OSError:
                        continue

            if not fds:
                time.sleep(1.0)
                continue

            try:
                readable, _, _ = select.select(list(fds.keys()), [], [], 1.0)
            except (OSError, ValueError):
                for fd in list(fds.keys()):
                    try:
                        os.fstat(fd)
                    except OSError:
                        fds.pop(fd, None)
                continue

            ev_size = _EVDEV_STRUCT.size
            for fd in readable:
                try:
                    buf = os.read(fd, ev_size * 32)
                except OSError:
                    fds.pop(fd, None)
                    try:
                        os.close(fd)
                    except OSError:
                        pass
                    meta_down_at = None
                    held_other_mods.clear()
                    continue

                if not buf:
                    fds.pop(fd, None)
                    try:
                        os.close(fd)
                    except OSError:
                        pass
                    continue

                for off in range(0, len(buf) - (len(buf) % ev_size), ev_size):
                    _, _, ev_type, code, value = _EVDEV_STRUCT.unpack_from(buf, off)
                    if ev_type != _EV_KEY or value == 2:
                        continue

                    if code in _OTHER_MODS:
                        if value == 1:
                            held_other_mods.add(code)
                            if meta_down_at is not None:
                                meta_chorded = True
                        elif value == 0:
                            held_other_mods.discard(code)
                        continue

                    if code in _DIRECT_QWEN_KEYS and value == 1:
                        meta_down_at = None
                        fire()
                        continue

                    if code in _META_KEYS:
                        if value == 1:
                            if not held_other_mods:
                                meta_down_at = time.monotonic()
                                meta_chorded = False
                            else:
                                meta_down_at = None
                        elif value == 0 and meta_down_at is not None:
                            dt = time.monotonic() - meta_down_at
                            meta_down_at = None
                            if not meta_chorded and not held_other_mods and 0.0 <= dt <= 0.60:
                                fire()
                        continue

                    if value == 1 and meta_down_at is not None:
                        meta_chorded = True
                        if code == 16:  # Win/Cmd + Q
                            meta_down_at = None
                            fire()

    threading.Thread(target=_worker, name="krotoa-qwen-hotkey", daemon=True).start()


def build_layout(
    shifted: bool,
    symbols: bool,
    ctrl: bool,
    alt: bool,
    hotspot_label: str,
    hotspot_state: str,
    top_menu: str,
    utilities: list[str] | None = None,
) -> list[KeyButton]:
    btns: list[KeyButton] = []

    if top_menu.startswith('make:'):
        page = int(top_menu.split(':')[1])
        names = utilities or []
        for index, name in enumerate(names[page*12:page*12+12]):
            btns.append(KeyButton(name, 'make-run:'+name,
                (8+(index%3)*237, 12+(index//3)*112, 229, 102), style='util'))
        pages=max(1,(len(names)+11)//12)
        for index,(label,action) in enumerate([
            ('Previous', 'menu:make:'+str((page-1)%pages)),
            ('Keyboard', 'menu:none'),
            ('Next', 'menu:make:'+str((page+1)%pages))]):
            btns.append(KeyButton(label,action,(8+index*237,468,229,84),style='active'))
        return btns

    # Row 0: Feature bar or inline 2-tap confirmation bar
    if top_menu == "power":
        btns.append(KeyButton("Shut Down", "power_off_exec", (8, 8, 244, 62), style="danger"))
        btns.append(KeyButton("Reboot", "reboot_exec", (260, 8, 244, 62), style="warn"))
        btns.append(KeyButton("Cancel", "menu:none", (512, 8, 200, 62), style="util"))
    elif top_menu == "black":
        btns.append(KeyButton("Black Hotspot", "black_hotspot_exec", (8, 8, 256, 62), style="black_mode"))
        btns.append(KeyButton("LTE Only", "black_lte_exec", (272, 8, 232, 62), style="black_lte"))
        btns.append(KeyButton("Cancel", "menu:none", (512, 8, 200, 62), style="util"))
    else:
        btns.append(KeyButton("Qwen Chat", "qwen", (8, 8, 174, 62), style="qwen"))
        btns.append(KeyButton(hotspot_label, "hotspot_toggle", (190, 8, 190, 62), style=f"hotspot_{hotspot_state}"))
        btns.append(KeyButton("Black Mode", "menu:black", (388, 8, 184, 62), style="black_mode"))
        btns.append(KeyButton("Power", "menu:power", (580, 8, 132, 62), style="danger"))

    # Row 1: Modifiers & cursor arrows
    mod_row = [
        ("Esc", "special:Escape"),
        ("Tab", "special:Tab"),
        ("Ctrl ●" if ctrl else "Ctrl", "mod:ctrl"),
        ("Alt ●" if alt else "Alt", "mod:alt"),
        ("←", "special:Left"),
        ("↑", "special:Up"),
        ("↓", "special:Down"),
        ("→", "special:Right"),
        ("^C", "ctrlkey:c"),
    ]
    for i, (lbl, act) in enumerate(mod_row):
        st = "active" if "●" in lbl else "util"
        btns.append(KeyButton(lbl, act, (8 + i * 79, 78, 73, 52), style=st))

    # Rows 2-4: Standard QWERTY or Symbol layers
    if symbols:
        r2 = list("`~-_=+[]{}")
        r3 = list("\\|;:'\",.<>")
        r4 = list("/?!@#$%^&")
        r5 = list("*()_+~'")
    elif shifted:
        r2 = list("!@#$%^&*()")
        r3 = list("QWERTYUIOP")
        r4 = list("ASDFGHJKL")
        r5 = list("ZXCVBNM")
    else:
        r2 = list("1234567890")
        r3 = list("qwertyuiop")
        r4 = list("asdfghjkl")
        r5 = list("zxcvbnm")

    for col, ch in enumerate(r2):
        btns.append(KeyButton(ch, f"char:{ch}", (8 + col * 71, 138, 65, 64)))
    for col, ch in enumerate(r3):
        btns.append(KeyButton(ch, f"char:{ch}", (8 + col * 71, 210, 65, 64)))
    for col, ch in enumerate(r4):
        btns.append(KeyButton(ch, f"char:{ch}", (43 + col * 71, 282, 65, 64)))

    # Row 5: Shift + ZXCVBNM + Backspace
    btns.append(KeyButton("Shift ●" if shifted else "Shift", "mod:shift", (8, 354, 98, 64), style="active" if shifted else "util"))
    for col, ch in enumerate(r5):
        btns.append(KeyButton(ch, f"char:{ch}", (114 + col * 71, 354, 65, 64)))
    btns.append(KeyButton("Bksp", "special:BackSpace", (614, 354, 98, 64), style="util"))

    # Row 6: Symbols toggle, /, -, Space, ., Enter
    btns.append(KeyButton("ABC" if symbols else "#+=", "mod:symbols", (8, 426, 98, 66), style="active" if symbols else "util"))
    btns.append(KeyButton("/", "char:/", (114, 426, 64, 66)))
    btns.append(KeyButton("-", "char:-", (186, 426, 64, 66)))
    btns.append(KeyButton("Space", "char: ", (258, 426, 244, 66)))
    btns.append(KeyButton(".", "char:.", (510, 426, 64, 66)))
    btns.append(KeyButton("Enter", "special:Return", (582, 426, 130, 66), style="enter"))

    # Row 7: Scroll, Clipboard, Info & Clear utilities
    bot_row = [
        ("PgUp", "scroll:up"),
        ("PgDn", "scroll:down"),
        ("Copy", "clip:copy"),
        ("Paste", "clip:paste"),
        ("Make", "menu:make:0"),
        ("Clear", "ctrlkey:l"),
    ]
    for i, (lbl, act) in enumerate(bot_row):
        btns.append(KeyButton(lbl, act, (8 + i * 118, 500, 112, 56), style="util"))

    return btns


STYLE_COLORS = {
    "key": ((31, 43, 64), (70, 96, 138)),
    "util": ((24, 33, 50), (58, 80, 116)),
    "active": ((32, 102, 76), (82, 196, 148)),
    "enter": ((34, 78, 142), (92, 148, 224)),
    "qwen": ((20, 96, 108), (72, 206, 220)),
    "hotspot_on": ((26, 98, 60), (80, 198, 132)),
    "hotspot_off": ((68, 48, 58), (138, 96, 114)),
    "hotspot_busy": ((112, 82, 24), (212, 168, 72)),
    "black_mode": ((16, 20, 34), (96, 132, 214)),
    "black_lte": ((26, 22, 52), (144, 122, 232)),
    "danger": ((118, 30, 42), (224, 92, 108)),
    "warn": ((122, 78, 20), (232, 168, 72)),
}


def query_hotspot_state() -> tuple[str, str]:
    try:
        p = subprocess.run(
            ["/usr/local/sbin/krotoa-hotspot-ctl", "status", "--json"],
            capture_output=True, text=True, timeout=4,
        )
        if p.returncode == 0 and p.stdout.strip():
            st = json.loads(p.stdout)
            if st.get("active"):
                return "Hotspot: ON", "on"
            return "Hotspot: OFF", "off"
    except Exception:
        pass
    return "Hotspot: ?", "off"


def main() -> int:
    import pygame

    xterm_pid = int(sys.argv[1])
    os.environ.setdefault("SDL_RENDER_DRIVER", "software")
    os.environ["SDL_MOUSE_FOCUS_CLICKTHROUGH"] = "1"
    os.environ["SDL_VIDEO_X11_WMCLASS"] = "krotoa-touch"

    pygame.display.init()
    info = pygame.display.Info()
    scr_w, scr_h = info.current_w, info.current_h
    panel_h = round(HEIGHT * scr_w / WIDTH)
    os.environ["SDL_VIDEO_WINDOW_POS"] = f"0,{scr_h - panel_h}"

    screen = pygame.display.set_mode((scr_w, panel_h), pygame.NOFRAME)
    pygame.display.set_caption("Krotoa Keyboard")
    pygame.mouse.set_visible(False)
    pygame.font.init()
    font = pygame.font.Font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    small = pygame.font.Font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
    canvas = pygame.Surface((WIDTH, HEIGHT))

    xctl = X11Controller(xterm_pid)
    panel_win = pygame.display.get_wm_info()["window"]
    xctl.keep_panel_unfocused(panel_win)
    xctl.x.XMoveResizeWindow(xctl.display, panel_win, 0, scr_h - panel_h, scr_w, panel_h)
    xctl.x.XFlush(xctl.display)

    for _ in range(50):
        if xctl.fit_xterm(scr_w, scr_h - panel_h):
            break
        time.sleep(0.1)

    shifted = False
    symbols = False
    ctrl = False
    alt = False
    top_menu = "none"
    utilities = make_targets()
    utility_process = None
    top_menu_opened_at = 0.0

    hs_lock = threading.Lock()
    hs_label, hs_state = query_hotspot_state()
    hs_busy = False
    last_hs_poll = time.monotonic()

    def toggle_hotspot_async() -> None:
        nonlocal hs_label, hs_state, hs_busy
        try:
            try:
                result = subprocess.run(["/usr/local/sbin/krotoa-hotspot-ctl", "toggle"],
                                        timeout=100, capture_output=True, text=True)
                message = (result.stdout + result.stderr).strip() or f"Hotspot exit {result.returncode}"
            except (OSError, subprocess.TimeoutExpired) as exc:
                message = f"Hotspot failed: {exc}"
            # Send the complete result into the visible terminal, not the X service journal.
            tty = subprocess.run(["ps", "-o", "tty=", "--ppid", str(xterm_pid)],
                                 capture_output=True, text=True).stdout.strip().splitlines()
            for name in tty:
                if name.strip().startswith("pts/"):
                    with open('/dev/' + name.strip(), 'w') as stream:
                        stream.write('\r\n' + message.replace('\n', '\r\n') + '\r\n')
                    break
        finally:
            lbl, st = query_hotspot_state()
            with hs_lock:
                hs_label, hs_state = lbl, st
                hs_busy = False

    dirty = True
    down_pos: tuple[float, float] | None = None
    hotkey_qwen_pending = threading.Event()
    hotkey_wake_event = pygame.USEREVENT + 7

    def _on_qwen_hotkey() -> None:
        hotkey_qwen_pending.set()
        try:
            pygame.event.post(pygame.event.Event(hotkey_wake_event))
        except Exception:
            pass

    start_evdev_qwen_hotkey_watcher(_on_qwen_hotkey)

    while Path(f"/proc/{xterm_pid}").exists():
        now = time.monotonic()
        if utility_process is not None:
            if utility_process.poll() is not None:
                utility_process = None
                xctl.target_pid = xterm_pid
            xctl.fit_xterm(scr_w, scr_h-panel_h)
        if top_menu != "none" and not top_menu.startswith("make:") and (now - top_menu_opened_at) >= 8.0:
            top_menu = "none"
            dirty = True

        if not hs_busy and now - last_hs_poll >= 30:
            lbl, st = query_hotspot_state()
            with hs_lock:
                if (lbl, st) != (hs_label, hs_state):
                    hs_label, hs_state = lbl, st
                    dirty = True
            last_hs_poll = now

        with hs_lock:
            cur_hs_lbl, cur_hs_st = hs_label, hs_state

        layout = build_layout(shifted, symbols, ctrl, alt, cur_hs_lbl, cur_hs_st, top_menu, utilities)

        if dirty:
            canvas.fill((14, 19, 30))
            for b in layout:
                bg, border = STYLE_COLORS.get(b.style, STYLE_COLORS["key"])
                pygame.draw.rect(canvas, bg, b.rect, border_radius=8)
                pygame.draw.rect(canvas, border, b.rect, 1, border_radius=8)
                use_font = small if len(b.label) >= 10 else font
                rendered = use_font.render(b.label, True, (240, 244, 250))
                tx = b.rect[0] + (b.rect[2] - rendered.get_width()) // 2
                ty = b.rect[1] + (b.rect[3] - rendered.get_height()) // 2
                canvas.blit(rendered, (tx, ty))
            screen.blit(pygame.transform.smoothscale(canvas, (scr_w, panel_h)), (0, 0))
            pygame.display.flip()
            dirty = False

        ev_first = pygame.event.wait(500)
        events = [ev_first, *pygame.event.get()] if ev_first.type != pygame.NOEVENT else []
        if hotkey_qwen_pending.is_set():
            hotkey_qwen_pending.clear()
            shifted = ctrl = alt = False
            trigger_qwen(xctl, xterm_pid)
            dirty = True
        for ev in events:
            if ev.type == pygame.QUIT:
                return 0
            if ev.type == getattr(pygame, "WINDOWEXPOSED", -1):
                dirty = True
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                down_pos = (ev.pos[0] * WIDTH / scr_w, ev.pos[1] * HEIGHT / panel_h)
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and down_pos is not None:
                ux, uy = ev.pos[0] * WIDTH / scr_w, ev.pos[1] * HEIGHT / panel_h
                dx, dy = down_pos
                down_pos = None
                if abs(ux - dx) > 35 or abs(uy - dy) > 35:
                    continue
                hit = next((b for b in layout if b.contains(ux, uy)), None)
                if hit is None:
                    continue
                dirty = True
                act = hit.action
                if act.startswith("menu:"):
                    target = act.split(":", 1)[1]
                    top_menu = target
                    top_menu_opened_at = time.monotonic()
                elif act.startswith('make-run:'):
                    name = act.split(':',1)[1]
                    if name in utilities:
                        if utility_process is not None:
                            utility_process.terminate()
                        utility_process = subprocess.Popen([
                            'xterm', '-name', 'krotoa-shell', '-title', 'make '+name,
                            '-fa', 'monospace', '-fs', '13', '-e', 'bash', '-c',
                            'make --no-print-directory -C /scripts "$1"; result=$?; printf "\\nExit %s. Press Enter to close.\\n" "$result"; read -r',
                            'utility', name])
                        xctl.target_pid = utility_process.pid
                        top_menu = 'none'
                elif act == "power_off_exec":
                    top_menu = "none"
                    subprocess.Popen(["/usr/local/sbin/krotoa-power", "off"])
                elif act == "reboot_exec":
                    top_menu = "none"
                    subprocess.Popen(["/usr/local/sbin/krotoa-power", "reboot"])
                elif act == "black_hotspot_exec":
                    top_menu = "none"
                    subprocess.Popen(["/usr/local/sbin/krotoa-black-hotspot", "on"])
                elif act == "black_lte_exec":
                    top_menu = "none"
                    subprocess.Popen(["/usr/local/sbin/krotoa-black-hotspot", "lte-only"])
                elif act == "mod:shift":
                    shifted = not shifted
                elif act == "mod:symbols":
                    symbols = not symbols
                    shifted = False
                elif act == "mod:ctrl":
                    ctrl = not ctrl
                elif act == "mod:alt":
                    alt = not alt
                elif act == "hotspot_toggle":
                    with hs_lock:
                        if not hs_busy:
                            hs_busy = True
                            hs_label, hs_state = "Hotspot: ...", "busy"
                            threading.Thread(target=toggle_hotspot_async, daemon=True).start()
                elif act == "qwen":
                    shifted = ctrl = alt = False
                    trigger_qwen(xctl, xterm_pid)
                elif act == "banner":
                    shifted = ctrl = alt = False
                    xctl.send_char("u", ctrl=True)
                    xctl.send_string("krotoa-tty1-banner\n")
                elif act.startswith("ctrlkey:"):
                    xctl.send_char(act.split(":", 1)[1], ctrl=True)
                    ctrl = alt = False
                elif act.startswith("scroll:"):
                    xctl.send_key("Prior" if act.endswith("up") else "Next", shift=True)
                elif act == "clip:copy":
                    xctl.send_key("c", shift=True, ctrl=True)
                elif act == "clip:paste":
                    xctl.send_key("v", shift=True, ctrl=True)
                elif act.startswith("special:"):
                    xctl.send_key(act.split(":", 1)[1], shift=shifted, ctrl=ctrl, alt=alt)
                    shifted = ctrl = alt = False
                elif act.startswith("char:"):
                    ch = act[5:]
                    xctl.send_char(ch, ctrl=ctrl, alt=alt)
                    if shifted:
                        shifted = False
                    ctrl = alt = False

    xctl.x.XCloseDisplay(xctl.display)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

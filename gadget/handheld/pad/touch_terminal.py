#!/usr/bin/env python3
"""Portrait touch controls for persistent ddgr and direct shell terminals."""
from __future__ import annotations
import ctypes as C
import os
from pathlib import Path
import sys
import time
import subprocess


class TerminalWindow:
    """Focus only the window belonging to our xterm child, before emitting keys."""
    def __init__(self, pid: int, include_children: bool = False):
        self.pid = pid
        self.include_children = include_children
        self.x = C.CDLL("libX11.so.6")
        signatures = {
            "XOpenDisplay": ([C.c_char_p], C.c_void_p),
            "XDefaultRootWindow": ([C.c_void_p], C.c_ulong),
            "XInternAtom": ([C.c_void_p, C.c_char_p, C.c_int], C.c_ulong),
            "XGetWindowProperty": ([C.c_void_p, C.c_ulong, C.c_ulong, C.c_long, C.c_long,
                                    C.c_int, C.c_ulong, C.POINTER(C.c_ulong), C.POINTER(C.c_int),
                                    C.POINTER(C.c_ulong), C.POINTER(C.c_ulong), C.POINTER(C.c_void_p)], C.c_int),
            "XSetInputFocus": ([C.c_void_p, C.c_ulong, C.c_int, C.c_ulong], C.c_int),
            "XRaiseWindow": ([C.c_void_p, C.c_ulong], C.c_int),
            "XMoveResizeWindow": ([C.c_void_p, C.c_ulong, C.c_int, C.c_int, C.c_uint, C.c_uint], C.c_int),
            "XFlush": ([C.c_void_p], C.c_int),
            "XFree": ([C.c_void_p], C.c_int),
            "XCloseDisplay": ([C.c_void_p], C.c_int),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.x, name)
            function.argtypes, function.restype = args, result
        self.display = self.x.XOpenDisplay(None)
        if not self.display:
            raise RuntimeError("X display is unavailable")
        self.root = self.x.XDefaultRootWindow(self.display)

    def property(self, window: int, name: str) -> list[int]:
        atom = self.x.XInternAtom(self.display, name.encode(), 0)
        actual, count, remaining = C.c_ulong(), C.c_ulong(), C.c_ulong()
        form, data = C.c_int(), C.c_void_p()
        rc = self.x.XGetWindowProperty(self.display, window, atom, 0, 4096, 0, 0,
                                      C.byref(actual), C.byref(form), C.byref(count),
                                      C.byref(remaining), C.byref(data))
        try:
            if rc or form.value != 32 or not data.value:
                return []
            values = C.cast(data, C.POINTER(C.c_ulong))
            return [values[i] for i in range(count.value)]
        finally:
            if data.value:
                self.x.XFree(data)

    def window(self) -> int | None:
        for win in self.property(self.root, "_NET_CLIENT_LIST"):
            owner = self.property(win, "_NET_WM_PID")
            if owner == [self.pid]:
                return win
            if self.include_children and owner:
                pid = owner[0]
                for _ in range(16):
                    try:
                        status = Path(f'/proc/{pid}/status').read_text()
                        pid = int(next(line.split()[1] for line in status.splitlines() if line.startswith('PPid:')))
                    except (OSError, StopIteration): break
                    if pid == self.pid: return win
                    if pid <= 1: break
        return None

    def focus(self) -> bool:
        win = self.window()
        if win is None:
            return False
        self.x.XSetInputFocus(self.display, win, 2, 0)
        self.x.XFlush(self.display)
        return True

    def show(self) -> bool:
        win = self.window()
        if win is None:
            return False
        self.x.XRaiseWindow(self.display, win)
        return self.focus()

    def keep_panel_unfocused(self, panel: int) -> None:
        # An on-screen keyboard must receive pointer events without taking
        # keyboard focus from the application it types into (ICCCM InputHint).
        class WMHints(C.Structure):
            _fields_ = [('flags', C.c_long), ('input', C.c_int), ('initial_state', C.c_int),
                        ('icon_pixmap', C.c_ulong), ('icon_window', C.c_ulong),
                        ('icon_x', C.c_int), ('icon_y', C.c_int),
                        ('icon_mask', C.c_ulong), ('window_group', C.c_ulong)]
        self.x.XGetWMHints.argtypes = [C.c_void_p, C.c_ulong]
        self.x.XGetWMHints.restype = C.POINTER(WMHints)
        self.x.XSetWMHints.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(WMHints)]
        self.x.XSetWMHints.restype = C.c_int
        hints = self.x.XGetWMHints(self.display, panel)
        value = hints.contents if hints else WMHints()
        value.flags |= 1
        value.input = 0
        self.x.XSetWMHints(self.display, panel, C.byref(value))
        if hints:
            self.x.XFree(hints)
        take_focus = self.x.XInternAtom(self.display, b'WM_TAKE_FOCUS', 0)
        protocols = [x for x in self.property(panel, 'WM_PROTOCOLS') if x != take_focus]
        self.x.XSetWMProtocols.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(C.c_ulong), C.c_int]
        self.x.XSetWMProtocols.restype = C.c_int
        atoms = (C.c_ulong * len(protocols))(*protocols)
        self.x.XSetWMProtocols(self.display, panel, atoms, len(protocols))
        self.x.XFlush(self.display)

    def fit(self, width: int, height: int) -> bool:
        win = self.window()
        if win is None:
            return False
        self.x.XMoveResizeWindow(self.display, win, 0, 0, width, height)
        self.x.XFlush(self.display)
        return True

    def clipboard_text(self) -> str:
        """Read UTF-8 CLIPBOARD without taking keyboard focus or ownership."""
        x, display = self.x, self.display
        x.XCreateSimpleWindow.argtypes = [C.c_void_p, C.c_ulong, C.c_int, C.c_int,
                                         C.c_uint, C.c_uint, C.c_uint, C.c_ulong, C.c_ulong]
        x.XCreateSimpleWindow.restype = C.c_ulong
        x.XConvertSelection.argtypes = [C.c_void_p] + [C.c_ulong]*5
        x.XCheckTypedWindowEvent.argtypes = [C.c_void_p, C.c_ulong, C.c_int, C.c_void_p]
        x.XDestroyWindow.argtypes = [C.c_void_p, C.c_ulong]
        requestor = x.XCreateSimpleWindow(display, self.root, 0, 0, 1, 1, 0, 0, 0)
        atom = lambda name: x.XInternAtom(display, name.encode(), 0)
        prop = atom('KROTOA_CLIPBOARD_READ')
        try:
            x.XConvertSelection(display, atom('CLIPBOARD'), atom('UTF8_STRING'), prop, requestor, 0)
            x.XFlush(display)
            event = (C.c_long * 24)()
            deadline = time.monotonic() + .5
            while not x.XCheckTypedWindowEvent(display, requestor, 31, C.byref(event)):
                if time.monotonic() >= deadline:
                    return ''
                time.sleep(.005)
            actual, count, remaining = C.c_ulong(), C.c_ulong(), C.c_ulong()
            form, data = C.c_int(), C.c_void_p()
            x.XGetWindowProperty(display, requestor, prop, 0, 16384, 1, 0,
                                 C.byref(actual), C.byref(form), C.byref(count),
                                 C.byref(remaining), C.byref(data))
            try:
                if form.value != 8 or not data.value or remaining.value:
                    return ''
                return C.string_at(data, count.value).decode('utf-8', errors='replace')
            finally:
                if data.value:
                    x.XFree(data)
        finally:
            x.XDestroyWindow(display, requestor)
            x.XFlush(display)


class XKeyboard:
    """Adapt Gadget's key emitter to XTest; no extra kernel module is needed."""
    def __init__(self, terminal):
        from evdev import ecodes as e
        from xterm_gamepad import _UNSHIFTED_MAP
        self.x, self.display = terminal.x, terminal.display
        self.xt = C.CDLL("libXtst.so.6")
        self.x.XStringToKeysym.argtypes = [C.c_char_p]
        self.x.XStringToKeysym.restype = C.c_ulong
        self.x.XKeysymToKeycode.argtypes = [C.c_void_p, C.c_ulong]
        self.x.XKeysymToKeycode.restype = C.c_uint
        self.xt.XTestFakeKeyEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
        self.xt.XTestFakeKeyEvent.restype = C.c_int
        names = {code: char for char, code in _UNSHIFTED_MAP.items() if char.isalnum()}
        names.update({e.KEY_SPACE: "space", e.KEY_MINUS: "minus", e.KEY_EQUAL: "equal",
                      e.KEY_LEFTBRACE: "bracketleft", e.KEY_RIGHTBRACE: "bracketright",
                      e.KEY_BACKSLASH: "backslash", e.KEY_SEMICOLON: "semicolon",
                      e.KEY_APOSTROPHE: "apostrophe", e.KEY_GRAVE: "grave",
                      e.KEY_COMMA: "comma", e.KEY_DOT: "period", e.KEY_SLASH: "slash",
                      e.KEY_LEFTSHIFT: "Shift_L", e.KEY_LEFTCTRL: "Control_L",
                      e.KEY_LEFTALT: "Alt_L", e.KEY_HOME: "Home", e.KEY_END: "End",
                      e.KEY_DELETE: "Delete", e.KEY_INSERT: "Insert",
                      e.KEY_ENTER: "Return", e.KEY_ESC: "Escape", e.KEY_TAB: "Tab",
                      e.KEY_BACKSPACE: "BackSpace", e.KEY_UP: "Up", e.KEY_DOWN: "Down",
                      e.KEY_LEFT: "Left", e.KEY_RIGHT: "Right",
                      e.KEY_PAGEUP: "Prior", e.KEY_PAGEDOWN: "Next"})
        self.codes = {code: self.x.XKeysymToKeycode(self.display, self.x.XStringToKeysym(name.encode()))
                      for code, name in names.items()}
        if not all(self.codes.values()):
            raise RuntimeError("X keyboard mapping is incomplete")
        self.held = set()

    def write(self, event_type, code, value):
        from evdev import ecodes as e
        if event_type != e.EV_KEY or value not in (0, 1):
            raise ValueError("Only keyboard press/release events are supported")
        self.xt.XTestFakeKeyEvent(self.display, self.codes[code], value, 0)
        if value:
            self.held.add(code)
        else:
            self.held.discard(code)

    def syn(self):
        self.x.XFlush(self.display)

    def stroke(self, stroke):
        from evdev import ecodes as e
        from xterm_gamepad import char_to_keyspec, emit_tap
        if stroke.kind == 'char':
            spec = char_to_keyspec(stroke.value)
            if spec is None:
                raise ValueError('Unsupported terminal character')
            key, shift = spec
            shift = shift or stroke.shift
        else:
            names = {'Escape': e.KEY_ESC, 'Tab': e.KEY_TAB, 'Left': e.KEY_LEFT,
                     'Right': e.KEY_RIGHT, 'Up': e.KEY_UP, 'Down': e.KEY_DOWN,
                     'Prior': e.KEY_PAGEUP, 'Next': e.KEY_PAGEDOWN, 'Home': e.KEY_HOME,
                     'End': e.KEY_END, 'Insert': e.KEY_INSERT, 'Delete': e.KEY_DELETE,
                     'BackSpace': e.KEY_BACKSPACE, 'Return': e.KEY_ENTER}
            key, shift = names[stroke.value], stroke.shift
        if stroke.alt:
            self.write(e.EV_KEY, e.KEY_LEFTALT, 1)
            self.syn()
        try:
            emit_tap(self, key, shift=shift, ctrl=stroke.ctrl)
        finally:
            if stroke.alt:
                self.write(e.EV_KEY, e.KEY_LEFTALT, 0)
                self.syn()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        from evdev import ecodes as e
        for code in tuple(self.held):
            self.write(e.EV_KEY, code, 0)
        self.syn()


def main() -> int:
    import pygame
    from evdev import ecodes as e
    from osk_popup import PopupState, load_history, save_history
    from touch_keys import WIDTH, HEIGHT, buttons, tap
    from touch_keys import Button
    from terminal_keys import TerminalKeys, Stroke, buttons as terminal_buttons, view_buttons, utility_buttons, utility_stroke
    from xterm_gamepad import emit_tap, emit_text, is_pid_alive, is_w3m_active
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'apps'))
    from app_home import Home

    target = int(sys.argv[1])
    shell_target = int(sys.argv[2]) if len(sys.argv) > 2 else None
    os.environ.setdefault("SDL_RENDER_DRIVER", "software")
    os.environ["SDL_MOUSE_FOCUS_CLICKTHROUGH"] = "1"
    os.environ["SDL_VIDEO_X11_WMCLASS"] = "krotoa-touch"
    pygame.display.init()
    info = pygame.display.Info()
    width, full_height = info.current_w, info.current_h
    height = round(HEIGHT * width / WIDTH)
    os.environ["SDL_VIDEO_WINDOW_POS"] = f"0,{full_height-height}"
    screen = pygame.display.set_mode((width, height), pygame.NOFRAME)
    pygame.display.set_caption("Krotoa keys")
    pygame.mouse.set_visible(False)
    pygame.font.init()
    font = pygame.font.Font("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 25)
    small = pygame.font.Font("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
    surface = pygame.Surface((WIDTH, HEIGHT))
    history = Path.home() / ".local/share/krotoa/ddgr_history.json"
    state = PopupState(history=load_history(history))
    terminal = TerminalWindow(target)
    terminal.keep_panel_unfocused(pygame.display.get_wm_info()['window'])
    shell = TerminalWindow(shell_target) if shell_target else None
    terminals = {'search': terminal}
    if shell:
        terminals['terminal'] = shell
    for window in terminals.values():
        for _ in range(40):
            if window.fit(width, full_height-height):
                break
            time.sleep(0.1)
        else:
            raise RuntimeError('A terminal did not open')
    view = 'home'
    home = Home()
    peripheral_process = None
    graphical = {}
    direct = TerminalKeys()
    dirty, browser, checked = True, False, 0.0
    down = None
    notice = 'Drag output to select; Copy / Paste below'

    with XKeyboard(terminal) as ui:
        while is_pid_alive(target):
            if view == 'home':
                view = home.run(pygame, terminal, width, full_height)
                screen = pygame.display.set_mode((width, height), pygame.NOFRAME)
                panel = pygame.display.get_wm_info()['window']
                terminal.keep_panel_unfocused(panel)
                terminal.x.XMoveResizeWindow(terminal.display, panel, 0, full_height-height, width, height)
                terminal.x.XRaiseWindow(terminal.display, panel)
                terminal.x.XFlush(terminal.display)
                if view == 'peripherals' and (not peripheral_process or peripheral_process.poll() is not None):
                    peripheral_process = subprocess.Popen(['xterm', '-name', 'krotoa-shell',
                        '-fa', 'DejaVu Sans Mono', '-fs', '16', '-bg', '#0f141e', '-fg', '#eef2f9',
                        '-sl', '10000', '-sb', '-rightbar', '-sk',
                        '-xrm', 'XTerm*selectToClipboard: true',
                        '-xrm', 'XTerm*VT100.translations: #override\\nCtrl Shift <Key>c: copy-selection(CLIPBOARD)\\nCtrl Shift <Key>v: insert-selection(CLIPBOARD)',
                        '-e', 'make', '--no-print-directory', '-s', '-C', '/mk/peripherals', 'run'])
                    previous = terminals.pop('peripherals', None)
                    if previous: previous.x.XCloseDisplay(previous.display)
                    terminals['peripherals'] = TerminalWindow(peripheral_process.pid)
                    for _ in range(40):
                        if terminals['peripherals'].fit(width, full_height-height): break
                        time.sleep(.1)
                if view in ('godot', 'solar'):
                    if view not in graphical or graphical[view].poll() is not None:
                        graphical[view] = subprocess.Popen(['make', '--no-print-directory', '-s', '-C', '/mk/'+view, 'run'])
                        previous = terminals.pop(view, None)
                        if previous: previous.x.XCloseDisplay(previous.display)
                        terminals[view] = TerminalWindow(graphical[view].pid, include_children=True)
                    for _ in range(100):
                        if terminals[view].fit(width, full_height-height): break
                        if graphical[view].poll() is not None: break
                        time.sleep(.1)
                    if not terminals[view].window():
                        home.error = 'App did not open. Check its Makefile in Terminal.'
                        view = 'home'
                        continue
                direct = TerminalKeys()
                terminals[view].show()
                dirty = True
            if view == 'peripherals' and peripheral_process.poll() is not None:
                view = 'home'
                continue
            if view in graphical and graphical[view].poll() is not None:
                view = 'home'
                continue
            if time.monotonic() - checked > 1:
                current = is_w3m_active(target)
                dirty = dirty or current != browser
                browser, checked = current, time.monotonic()
            if dirty:
                surface.fill((16, 22, 34))
                if view == 'search':
                    pygame.draw.rect(surface, (10, 15, 24), (8, 164, 704, 62), border_radius=8)
                    text = state.text[:state.cursor] + "│" + state.text[state.cursor:]
                    surface.blit(font.render(text[-43:], True, (238, 242, 249)), (20, 178))
                    layout = [b for b in buttons(state, browser) if not b.action.startswith('cursor_')]
                    layout += [Button('Cursor ←', 'cursor_left', (364, 628, 170, 44)),
                               Button('Cursor →', 'cursor_right', (542, 628, 170, 44))]
                else:
                    layout = terminal_buttons(direct)
                if shell:
                    layout += view_buttons()
                layout += utility_buttons()
                for b in layout:
                    bg = (28, 82, 60) if b.label == "GO" else (31, 43, 64)
                    if b.action == 'view:' + view or '●' in b.label:
                        bg = (28, 82, 60)
                    pygame.draw.rect(surface, bg, b.rect, border_radius=7)
                    pygame.draw.rect(surface, (66, 90, 130), b.rect, 1, border_radius=7)
                    label = font.render(b.label, True, (238, 242, 249))
                    if label.get_width() > b.rect[2]-12:
                        label = small.render(b.label[:44], True, (238, 242, 249))
                    surface.blit(label, (b.rect[0]+(b.rect[2]-label.get_width())//2,
                                         b.rect[1]+(b.rect[3]-label.get_height())//2))
                if view == 'terminal':
                    surface.blit(small.render(notice[:38], True, (68, 198, 190)), (364, 640))
                screen.blit(pygame.transform.smoothscale(surface, (width, height)), (0, 0))
                pygame.display.flip()
                dirty = False
            events = [pygame.event.wait(150), *pygame.event.get()]
            for event in events:
                if event.type == pygame.QUIT:
                    return 0
                if event.type == getattr(pygame, "WINDOWEXPOSED", -1):
                    dirty = True
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    down = (event.pos[0]*WIDTH/width, event.pos[1]*HEIGHT/height)
                if event.type != pygame.MOUSEBUTTONUP or event.button != 1 or down is None:
                    continue
                x, y = event.pos[0]*WIDTH/width, event.pos[1]*HEIGHT/height
                if view == 'search' and state.mode == "wheel" and 236 <= down[1] < 536 and abs(y-down[1]) > 35:
                    state.drum = 0 if down[0] < 200 else 1
                    state.step_wheel(round((down[1]-y)/45))
                    command = None
                elif abs(x-down[0]) < 30 and abs(y-down[1]) < 30:
                    hit = next((b for b in layout if b.contains(x, y)), None)
                    if hit and hit.action.startswith('view:'):
                        view = hit.action.split(':')[1]
                        direct.ctrl = direct.alt = False
                        if view != 'home': terminals[view].show()
                        command = None
                    elif hit and hit.action.startswith('utility:'):
                        action = hit.action.split(':')[1]
                        if action == 'password':
                            if not shell:
                                continue
                            view = view if view == 'peripherals' else 'terminal'
                            direct = TerminalKeys()
                            terminals[view].show()
                            notice = 'Password: lowercase; sudo shows *'
                        if action == 'paste' and view == 'search' and not browser:
                            text = terminal.clipboard_text()
                            if text:
                                state.insert(' '.join(text.split())[:4096])
                        elif terminals[view].focus():
                            time.sleep(0.03)
                            if view in ('godot', 'solar') and action in ('copy', 'paste'):
                                ui.stroke(Stroke('char', 'c' if action == 'copy' else 'v', ctrl=True))
                            else:
                                ui.stroke(utility_stroke(action, view in ('godot', 'solar') or (view == 'search' and browser)))
                        command = None
                    elif hit and view in ('terminal', 'peripherals', 'godot', 'solar'):
                        if terminals[view].focus():
                            time.sleep(0.03)
                            stroke = direct.press(hit.action)
                            if stroke:
                                ui.stroke(stroke)
                        command = None
                    elif hit and hit.action.startswith('cursor_'):
                        state.move_cursor(-1 if hit.action.endswith('left') else 1)
                        command = None
                    elif view == 'search':
                        command = tap(state, x, y, browser)
                    else:
                        command = None
                else:
                    command = None
                down, dirty = None, True
                if command is None or not terminal.focus():
                    continue
                time.sleep(0.03)
                if command == "submit":
                    emit_text(ui, state.text)
                    save_history(history, state.text)
                    state.history = load_history(history)
                    state.clear()
                elif command.startswith("result:"):
                    emit_text(ui, command.split(":")[1])
                elif command in ("next", "previous"):
                    emit_text(ui, "n" if command == "next" else "p")
                elif command in ("bookmark", "bookmarks"):
                    # w3m uses Meta+a / Meta+b. ESC is its portable Meta prefix.
                    emit_tap(ui, e.KEY_ESC)
                    emit_tap(ui, e.KEY_A if command == "bookmark" else e.KEY_B)
                else:
                    keys = {"enter": (e.KEY_ENTER, False), "back": (e.KEY_B, True),
                            "tab": (e.KEY_TAB, False),
                            "find": (e.KEY_SLASH, False), "close_browser": (e.KEY_Q, False),
                            "up": (e.KEY_UP, False), "down": (e.KEY_DOWN, False),
                            "page_up": (e.KEY_PAGEUP, not browser),
                            "page_down": (e.KEY_PAGEDOWN, not browser)}
                    key, shift = keys[command]
                    emit_tap(ui, key, shift=shift)
    for window in terminals.values():
        window.x.XCloseDisplay(window.display)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""A Textual widget that runs a subprocess on a PTY and shows its terminal."""
import asyncio
import fcntl
import os
import pty
import signal
import struct
import termios
from dataclasses import dataclass

import pyte
from rich.style import Style
from rich.text import Text
from textual.message import Message
from textual.widget import Widget


# ANSI 256-colour palette for the usual 16 names pyte emits.
NAMED = {
    'black': 'black', 'red': 'red', 'green': 'green', 'brown': 'yellow',
    'blue': 'blue', 'magenta': 'magenta', 'cyan': 'cyan', 'white': 'white',
    'default': None,
}


def _colour(name):
    if not name or name == 'default':
        return None
    if name in NAMED:
        return NAMED[name]
    if len(name) == 6 and all(c in '0123456789abcdefABCDEF' for c in name):
        return '#' + name.lower()
    return None


# Textual key name -> bytes sent to the PTY. Normal-mode (not application) cursor keys.
KEY_SEQ = {
    'enter': b'\r',
    'tab': b'\t',
    'shift+tab': b'\x1b[Z',
    'escape': b'\x1b',
    'backspace': b'\x7f',
    'delete': b'\x1b[3~',
    'home': b'\x1b[H',
    'end': b'\x1b[F',
    'pageup': b'\x1b[5~',
    'pagedown': b'\x1b[6~',
    'up': b'\x1b[A', 'down': b'\x1b[B', 'right': b'\x1b[C', 'left': b'\x1b[D',
    'space': b' ',
}
_FKEY = {1: b'\x1bOP', 2: b'\x1bOQ', 3: b'\x1bOR', 4: b'\x1bOS',
         5: b'\x1b[15~', 6: b'\x1b[17~', 7: b'\x1b[18~', 8: b'\x1b[19~',
         9: b'\x1b[20~', 10: b'\x1b[21~', 11: b'\x1b[23~', 12: b'\x1b[24~'}
for i, seq in _FKEY.items():
    KEY_SEQ[f'f{i}'] = seq


class PTYTerminal(Widget, can_focus=True):
    """A terminal for one subprocess, drawn inside another Textual widget."""

    DEFAULT_CSS = """
    PTYTerminal { background: #00101c; color: #d8d8d8; }
    """

    @dataclass
    class Exited(Message):
        """Sent when the subprocess finishes. Code 255 means ssh/blessh error."""
        code: int

    def __init__(self, argv, env=None, *, cwd=None, id=None):
        super().__init__(id=id)
        self._argv = list(argv)
        self._env = env
        self._cwd = cwd
        self.pid = -1
        self.fd = -1
        self.vt = None       # pyte.Screen; `screen` is Textual's own attribute.
        self.stream = None
        self._reader_added = False

    def on_mount(self):
        # The widget's size may not be known yet; use a safe default and resize on first on_resize.
        cols = max(2, self.size.width or 80)
        rows = max(2, self.size.height or 24)
        self.vt = pyte.Screen(cols, rows)
        self.stream = pyte.ByteStream(self.vt)
        pid, fd = pty.fork()
        if pid == 0:
            try:
                env = dict(self._env or os.environ)
                env.setdefault('TERM', 'xterm-256color')
                env['COLUMNS'] = str(cols)
                env['LINES'] = str(rows)
                if self._cwd:
                    os.chdir(self._cwd)
                os.execvpe(self._argv[0], self._argv, env)
            except OSError as exc:
                os.write(2, f'exec {self._argv[0]!r}: {exc}\n'.encode())
                os._exit(127)
        self.pid, self.fd = pid, fd
        # Non-blocking reads: the asyncio reader drains whatever is available each wakeup.
        flags = fcntl.fcntl(fd, fcntl.F_GETFL)
        fcntl.fcntl(fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)
        self._apply_winsz(rows, cols)
        asyncio.get_running_loop().add_reader(fd, self._on_readable)
        self._reader_added = True
        self.focus()

    def on_unmount(self):
        self._shutdown(reap=True)

    def _apply_winsz(self, rows, cols):
        try:
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))
        except OSError:
            pass

    def on_resize(self, event):
        cols = max(2, event.size.width)
        rows = max(2, event.size.height)
        if self.vt and (self.vt.columns != cols or self.vt.lines != rows):
            self.vt.resize(rows, cols)
            if self.fd >= 0:
                self._apply_winsz(rows, cols)
            self.refresh()

    def _on_readable(self):
        try:
            data = os.read(self.fd, 65536)
        except BlockingIOError:
            return
        except OSError:
            data = b''
        if not data:
            self._shutdown(reap=True)
            return
        try:
            self.stream.feed(data)
        except Exception:
            pass
        self.refresh()

    def _shutdown(self, reap):
        if self._reader_added:
            try:
                asyncio.get_running_loop().remove_reader(self.fd)
            except (RuntimeError, ValueError, OSError):
                pass
            self._reader_added = False
        code = 0
        if reap and self.pid > 0:
            try:
                _pid, status = os.waitpid(self.pid, os.WNOHANG)
                if _pid == 0:
                    # Child still alive after the PTY closed: kill it and reap.
                    try:
                        os.kill(self.pid, signal.SIGHUP)
                    except ProcessLookupError:
                        pass
                    _pid, status = os.waitpid(self.pid, 0)
                if os.WIFEXITED(status):
                    code = os.WEXITSTATUS(status)
                elif os.WIFSIGNALED(status):
                    code = 128 + os.WTERMSIG(status)
            except (ChildProcessError, OSError):
                pass
            self.pid = -1
        if self.fd >= 0:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = -1
        if reap:
            self.post_message(self.Exited(code))

    def on_key(self, event):
        if self.fd < 0 or self.vt is None:
            return
        seq = self._key_to_bytes(event)
        if seq is None:
            return
        event.stop()
        event.prevent_default()
        try:
            os.write(self.fd, seq)
        except OSError:
            pass

    @staticmethod
    def _key_to_bytes(event):
        key = event.key
        # Ctrl+letter: translate to the matching control byte.
        if key.startswith('ctrl+') and len(key) == 6 and key[-1].isalpha():
            return bytes([ord(key[-1].lower()) - ord('a') + 1])
        if key in ('ctrl+@', 'ctrl+space'):
            return b'\x00'
        if key == 'ctrl+?':
            return b'\x7f'
        # Alt+<key>: prefix with ESC. Only handle alt+<printable>.
        if key.startswith('alt+') and event.character and len(event.character) == 1:
            return b'\x1b' + event.character.encode('utf-8', 'replace')
        if key in KEY_SEQ:
            return KEY_SEQ[key]
        if event.character:
            try:
                return event.character.encode('utf-8', 'replace')
            except Exception:
                return None
        return None

    def render(self):
        text = Text(no_wrap=True, overflow='ellipsis')
        if self.vt is None:
            return text
        buf = self.vt.buffer
        cursor_x, cursor_y = self.vt.cursor.x, self.vt.cursor.y
        cursor_hidden = self.vt.cursor.hidden
        cols, rows = self.vt.columns, self.vt.lines
        # Reserve one column: Textual still wraps on the last cell otherwise.

        for y in range(rows):
            row = buf[y]
            for x in range(cols):
                cell = row[x]
                ch = cell.data if cell.data else ' '
                fg = _colour(cell.fg)
                bg = _colour(cell.bg)
                if cell.reverse:
                    fg, bg = bg, fg
                if not cursor_hidden and x == cursor_x and y == cursor_y:
                    fg, bg = bg or 'black', fg or 'white'
                style = Style(color=fg, bgcolor=bg,
                              bold=cell.bold, italic=cell.italics, underline=cell.underscore)
                text.append(ch, style=style)
            if y < rows - 1:
                text.append('\n')
        return text

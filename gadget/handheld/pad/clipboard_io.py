"""Shared clipboard + tmux copy-mode/scroll/paste helpers for Gadget Terminal.

Synchronizes copied text across:
  1. /tmp/gpi-clipboard.txt (fast atomic file shared with On-Screen Keyboard & scripts)
  2. tmux -L gpi paste buffer (when tmux session is active)
  3. X11 CLIPBOARD + PRIMARY via xclip (non-blocking DEVNULL stdio so xclip's
     forked selection daemon never hangs Python subprocess calls).
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess

CLIPBOARD_PATH = Path(os.environ.get("GPI_CLIPBOARD_FILE", "/tmp/gpi-clipboard.txt"))
TMUX_SOCKET = "gpi"


@dataclass
class TmuxPaneState:
    active: bool = False
    in_copy_mode: bool = False
    selection_present: bool = False
    scroll_position: int = 0
    pane_pid: int = 0
    cursor_x: int = 0
    cursor_y: int = 0
    sel_start_x: int = 0
    sel_start_y: int = 0


def _has_bin(name: str) -> bool:
    return shutil.which(name) is not None


def _run_tmux(args: list[str], input_bytes: bytes | None = None, timeout: float = 0.8) -> subprocess.CompletedProcess[bytes] | None:
    if not _has_bin("tmux"):
        return None
    try:
        return subprocess.run(
            ["tmux", "-L", TMUX_SOCKET, *args],
            input=input_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
        )
    except Exception:
        return None


def get_tmux_state(socket_name: str | None = None) -> TmuxPaneState:
    if not _has_bin("tmux"):
        return TmuxPaneState()
    sock = socket_name or TMUX_SOCKET
    try:
        proc = subprocess.run(
            [
                "tmux",
                "-L",
                sock,
                "display-message",
                "-p",
                "#{pane_in_mode}|#{selection_present}|#{scroll_position}|#{pane_pid}|#{copy_cursor_x}|#{copy_cursor_y}|#{selection_start_x}|#{selection_start_y}",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=0.5,
            check=False,
        )
    except Exception:
        return TmuxPaneState()
    if proc.returncode != 0:
        return TmuxPaneState()
    parts = proc.stdout.decode("utf-8", errors="ignore").strip().split("|")
    if len(parts) != 8:
        return TmuxPaneState()

    def _p(idx: int) -> int:
        s = parts[idx].strip()
        return int(s) if s.lstrip("-").isdigit() else 0

    return TmuxPaneState(
        active=True,
        in_copy_mode=parts[0] == "1",
        selection_present=parts[1] == "1",
        scroll_position=_p(2),
        pane_pid=_p(3),
        cursor_x=_p(4),
        cursor_y=_p(5),
        sel_start_x=_p(6),
        sel_start_y=_p(7),
    )


def write_clipboard(text: str, clip_path: Path | None = None) -> None:
    if text is None:
        return
    target = clip_path or CLIPBOARD_PATH
    try:
        tmp = target.with_name(f".{target.name}.tmp.{os.getpid()}")
        tmp.write_text(text, encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(target)
    except OSError:
        try:
            target.write_text(text, encoding="utf-8")
        except OSError:
            pass

    data = text.encode("utf-8", errors="replace")
    st = get_tmux_state()
    if st.active:
        _run_tmux(["load-buffer", "-"], input_bytes=data, timeout=0.6)

    if os.environ.get("DISPLAY") and _has_bin("xclip"):
        for sel in ("clipboard", "primary"):
            try:
                p = subprocess.Popen(
                    ["xclip", "-i", "-selection", sel],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                p.communicate(input=data, timeout=0.5)
            except Exception:
                pass


def read_clipboard(clip_path: Path | None = None) -> str:
    target = clip_path or CLIPBOARD_PATH
    try:
        if target.is_file():
            val = target.read_text(encoding="utf-8", errors="replace")
            if val:
                return val
    except OSError:
        pass

    st = get_tmux_state()
    if st.active:
        res = _run_tmux(["show-buffer"], timeout=0.5)
        if res and res.returncode == 0 and res.stdout:
            val = res.stdout.decode("utf-8", errors="replace")
            if val:
                return val

    if os.environ.get("DISPLAY") and _has_bin("xclip"):
        for sel in ("clipboard", "primary"):
            try:
                proc = subprocess.run(
                    ["xclip", "-o", "-selection", sel],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=0.4,
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout:
                    return proc.stdout.decode("utf-8", errors="replace")
            except Exception:
                continue
    return ""


def tmux_scroll_up() -> bool:
    st = get_tmux_state()
    if not st.active:
        return False
    if not st.in_copy_mode:
        # Enter copy-mode right above the shell prompt so recent agent output is under the cursor
        _run_tmux(["copy-mode"])
        _run_tmux(["send-keys", "-X", "cursor-up"])
        _run_tmux(["send-keys", "-X", "cursor-up"])
    else:
        _run_tmux(["send-keys", "-X", "halfpage-up"])
    return True


def tmux_scroll_down() -> bool:
    st = get_tmux_state()
    if not st.active:
        return False
    if not st.in_copy_mode:
        return True
    if st.scroll_position <= 0:
        _run_tmux(["send-keys", "-X", "cancel"])
    else:
        _run_tmux(["send-keys", "-X", "halfpage-down"])
    return True


def tmux_move_copy_cursor(dx: int, dy: int) -> bool:
    """Move cursor in tmux copy-mode directly via -X commands (preserves multi-line selection)."""
    st = get_tmux_state()
    if not (st.active and st.in_copy_mode):
        return False
    if dy < 0:
        _run_tmux(["send-keys", "-X", "cursor-up"])
    elif dy > 0:
        _run_tmux(["send-keys", "-X", "cursor-down"])
    if dx < 0:
        _run_tmux(["send-keys", "-X", "cursor-left"])
    elif dx > 0:
        _run_tmux(["send-keys", "-X", "cursor-right"])
    return True


def tmux_jump_line_edge() -> bool:
    """Toggle cursor between end-of-line and start-of-line inside tmux copy-mode."""
    st = get_tmux_state()
    if not (st.active and st.in_copy_mode):
        return False
    before_x = st.cursor_x
    _run_tmux(["send-keys", "-X", "end-of-line"])
    after = get_tmux_state()
    if after.cursor_x == before_x and before_x > 0:
        _run_tmux(["send-keys", "-X", "start-of-line"])
    return True


def _finish_selection_copy(st: TmuxPaneState) -> str:
    """Finalize active multi-line or single-line selection, sync clipboard, and exit copy-mode."""
    # Convenience: if user anchored at col 0 and moved straight vertically (cursor_x still 0),
    # include the full ending line rather than stopping at col 0 of the last line.
    if st.sel_start_x == 0 and st.cursor_x == 0 and st.cursor_y >= st.sel_start_y:
        _run_tmux(["send-keys", "-X", "end-of-line"])
    _run_tmux(["send-keys", "-X", "copy-selection-and-cancel"])
    _run_tmux(["refresh-client", "-S"])
    res = _run_tmux(["show-buffer"])
    copied = (res.stdout.decode("utf-8", errors="replace").rstrip("\r\n")) if (res and res.returncode == 0) else ""
    if copied:
        write_clipboard(copied)
    return copied


def tmux_toggle_mark_or_copy() -> str | None:
    """In tmux copy-mode: A 1st press = Select Start; A 2nd press = Select End & Copy."""
    st = get_tmux_state()
    if not (st.active and st.in_copy_mode):
        return None
    if not st.selection_present:
        _run_tmux(["send-keys", "-X", "begin-selection"])
        _run_tmux(["refresh-client", "-S"])
        return None
    return _finish_selection_copy(st)


def tmux_copy_current_line() -> str:
    """In tmux copy-mode: select entire current line, copy trimmed line to clipboard, and exit."""
    st = get_tmux_state()
    if not (st.active and st.in_copy_mode):
        return ""
    _run_tmux(["send-keys", "-X", "select-line"])
    _run_tmux(["send-keys", "-X", "copy-selection-and-cancel"])
    _run_tmux(["refresh-client", "-S"])
    res = _run_tmux(["show-buffer"])
    copied = (res.stdout.decode("utf-8", errors="replace").strip()) if (res and res.returncode == 0) else ""
    if copied:
        write_clipboard(copied)
    return copied


def tmux_copy_and_paste_active() -> str:
    """In tmux copy-mode (X): if selecting, finish multi-line copy & paste; else paste clipboard (or current line)."""
    st = get_tmux_state()
    if not (st.active and st.in_copy_mode):
        return ""
    if st.selection_present:
        copied = _finish_selection_copy(st)
        if copied:
            tmux_paste_text(copied)
        return copied

    existing = read_clipboard()
    if existing:
        _run_tmux(["send-keys", "-X", "cancel"])
        _run_tmux(["refresh-client", "-S"])
        tmux_paste_text(existing)
        return existing

    copied_line = tmux_copy_current_line()
    if copied_line:
        tmux_paste_text(copied_line)
    return copied_line


def tmux_cancel_copy_mode(clear_selection_first: bool = True) -> None:
    st = get_tmux_state()
    if not (st.active and st.in_copy_mode):
        return
    if clear_selection_first and st.selection_present:
        _run_tmux(["send-keys", "-X", "clear-selection"])
    else:
        _run_tmux(["send-keys", "-X", "cancel"])
    _run_tmux(["refresh-client", "-S"])


def tmux_paste_text(text: str) -> bool:
    """Load text into tmux buffer and bracket-paste (-p) into active pane without auto-executing."""
    if not text:
        return False
    st = get_tmux_state()
    if not st.active:
        return False
    if st.in_copy_mode:
        _run_tmux(["send-keys", "-X", "cancel"])
        _run_tmux(["refresh-client", "-S"])
    res_load = _run_tmux(["load-buffer", "-"], input_bytes=text.encode("utf-8", errors="replace"))
    if not res_load or res_load.returncode != 0:
        return False
    res_paste = _run_tmux(["paste-buffer", "-p", "-r"])
    return bool(res_paste and res_paste.returncode == 0)

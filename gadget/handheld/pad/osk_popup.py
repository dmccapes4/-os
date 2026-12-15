#!/usr/bin/env python3
"""624x294 On-Screen Keyboard & RetroFlag-Style Text Wheel Popup for ddgr + w3m.

Summoned over xterm with Select (or short tap on Flag); D-Pad navigates keys or
rolls the notched thumbwheel; Flag (BTN_MODE) enters the text and drops the popup.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import select
import string
import sys
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
try:
    import pygame
except ImportError:  # pragma: no cover - allows headless host .venv state unit tests
    pygame = None  # type: ignore[assignment]

from clipboard_io import read_clipboard, write_clipboard

POPUP_W = 624
POPUP_H = 294
POPUP_X = 8
POPUP_Y = 178
POPUP_TITLE = "GPi Keyboard Popup"

# GPi Case 2W (045e:028e xpad) evdev keycodes -> faceplate labels on this unit:
EV_BTN_B = 304       # South button ("B" on GPi faceplate)
EV_BTN_A = 305       # East button ("A" on GPi faceplate)
EV_BTN_X = 307       # North button ("X" on GPi faceplate)
EV_BTN_Y = 308       # West button ("Y" on GPi faceplate)
EV_BTN_L = 310       # Left shoulder ("L")
EV_BTN_R = 311       # Right shoulder ("R")
EV_BTN_SELECT = 314  # Diagonal left pill ("Select" / special button)
EV_BTN_START = 315   # Diagonal right pill ("Start")
EV_BTN_FLAG = 316    # Round bottom-right RetroFlag Home button ("Flag")

ABS_HAT0X = 16
ABS_HAT0Y = 17

UI_SANS = (
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
UI_BOLD = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)
UI_MONO = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
)

COL_BG = (16, 22, 34)
COL_PANEL = (23, 32, 48)
COL_HEADER = (26, 37, 56)
COL_INPUT_BG = (10, 15, 24)
COL_KEY = (31, 43, 64)
COL_KEY_ACT = (38, 54, 80)
COL_KEY_SEL = (240, 188, 84)
COL_KEY_SEL_TXT = (14, 18, 28)
COL_BORDER = (66, 90, 130)
COL_OUTER = (110, 148, 204)
COL_GOLD = (240, 188, 84)
COL_TEAL = (68, 198, 190)
COL_GREEN = (74, 190, 126)
COL_TEXT = (238, 242, 249)
COL_MUTED = (146, 164, 194)
COL_NOTCH = (52, 70, 100)

GRID_LOWER: tuple[tuple[str, ...], ...] = (
    ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0"),
    ("q", "w", "e", "r", "t", "y", "u", "i", "o", "p"),
    ("a", "s", "d", "f", "g", "h", "j", "k", "l", "'"),
    ("z", "x", "c", "v", "b", "n", "m", "-", ".", ","),
)

GRID_SHIFT: tuple[tuple[str, ...], ...] = (
    ("!", "@", "#", "$", "%", "^", "&", "*", "(", ")"),
    ("Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P"),
    ("A", "S", "D", "F", "G", "H", "J", "K", "L", '"'),
    ("Z", "X", "C", "V", "B", "N", "M", "_", "/", ":"),
)

GRID_SYMBOLS = tuple(tuple((string.punctuation + " " * 40)[i:i+10]) for i in range(0, 40, 10))


def grid_for(state):
    return GRID_SYMBOLS if state.symbols else (GRID_SHIFT if state.shifted else GRID_LOWER)


# Row 4 action buttons: (id, label, start_col, end_col_inclusive)
ACTION_KEYS: tuple[tuple[str, str, int, int], ...] = (
    ("SHIFT", "SHF", 0, 1),
    ("SPACE", "SPACE", 2, 4),
    ("BKSP", "BKSP", 5, 6),
    ("CLEAR", "CLR", 7, 7),
    ("ENTER", "GO", 8, 8),
    ("PASTE", "PST", 9, 9),
)

WHEEL_LOWER: tuple[str, ...] = (
    " ",
    "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m",
    "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z",
    "0", "1", "2", "3", "4", "5", "6", "7", "8", "9",
    "-", ".", "/", "?", "!", "'", ":",
)

WHEEL_LOWER += tuple(c for c in string.punctuation if c not in WHEEL_LOWER)

WHEEL_SHIFT: tuple[str, ...] = (
    " ",
    "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M",
    "N", "O", "P", "Q", "R", "S", "T", "U", "V", "W", "X", "Y", "Z",
    "!", "@", "#", "$", "%", "^", "&", "*", "(", ")",
    "_", "+", '"', "/", "?", ":", ";",
)

DEFAULT_QUICK_TOKENS: tuple[str, ...] = (
    "koine ",
    "greek ",
    "lexicon ",
    "morphology ",
    "debian ",
    "raspberry pi ",
    "!w ",
    "!gh ",
    "!deb ",
    "site:wikipedia.org ",
    "site:github.com ",
    ".org",
    ".com",
)

SHELL_QUICK_TOKENS: tuple[str, ...] = (
    "^C",
    "su -",
    "sudo -i",
    "sudo ",
    "ls -la",
    "/scripts/qwen_chat.py",
    "/clear",
    "exit",
    "systemctl status ",
    "ip a",
    "df -h",
)

_FONTS: dict[str, object] = {}


def pick_font(paths: tuple[str, ...], size: int) -> object:
    for p in paths:
        if Path(p).is_file():
            return pygame.font.Font(p, size)
    return pygame.font.SysFont("sans", size)


def get_fonts() -> dict[str, pygame.font.Font]:
    if not _FONTS:
        pygame.font.init()
        _FONTS["hdr"] = pick_font(UI_BOLD, 14)
        _FONTS["input"] = pick_font(UI_MONO, 16)
        _FONTS["key"] = pick_font(UI_BOLD, 17)
        _FONTS["act"] = pick_font(UI_BOLD, 13)
        _FONTS["wheel_lg"] = pick_font(UI_MONO, 20)
        _FONTS["wheel_sm"] = pick_font(UI_MONO, 14)
        _FONTS["token"] = pick_font(UI_SANS, 14)
        _FONTS["token_b"] = pick_font(UI_BOLD, 14)
        _FONTS["xs"] = pick_font(UI_SANS, 12)
    return _FONTS


def load_history(path: Path, limit: int = 8) -> list[str]:
    try:
        if path.is_file():
            items = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(items, list):
                return [str(x) for x in items if isinstance(x, str) and x.strip()][:limit]
    except Exception:
        pass
    return []


def save_history(path: Path, query: str, limit: int = 12) -> None:
    cleaned = query.strip()
    if not cleaned:
        return
    existing = [q for q in load_history(path, limit=limit) if q != cleaned]
    existing.insert(0, cleaned)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(existing[:limit], ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


@dataclass
class PopupResult:
    submitted: bool
    text: str
    mode: str
    exit_app: bool = False


@dataclass
class PopupState:
    mode: str = "grid"  # "grid" or "wheel"
    text: str = ""
    cursor: int = 0
    shifted: bool = False
    symbols: bool = False
    # Grid coordinates: row 0..4, col 0..9 (starts on home-row 'f' at row=2, col=3)
    row: int = 2
    col: int = 3
    # Wheel state: drum 0 = left char thumbwheel, drum 1 = right quick-token/history wheel
    drum: int = 0
    char_idx: int = 1  # starts on 'a' (index 0 is space)
    token_idx: int = 0
    history: list[str] = field(default_factory=list)
    quick_tokens: tuple[str, ...] = DEFAULT_QUICK_TOKENS
    clipboard_text: str = ""
    submitted: bool = False
    cancelled: bool = False
    exit_app: bool = False

    def tokens(self) -> list[tuple[str, str]]:
        """Return (badge, value) pairs combining clipboard, history, and quick tokens."""
        out: list[tuple[str, str]] = []
        if self.clipboard_text.strip():
            out.append(("CLIP", self.clipboard_text))
        if self.text.strip():
            out.append(("COPY", self.text))
        for h in self.history[:6]:
            out.append(("HIST", h))
        for t in self.quick_tokens:
            out.append(("TOKEN", t))
        return out

    def insert(self, s: str) -> None:
        if not s:
            return
        self.text = self.text[: self.cursor] + s + self.text[self.cursor :]
        self.cursor += len(s)

    def backspace(self) -> bool:
        """Delete char before cursor. Returns False if text was already empty."""
        if not self.text:
            return False
        if self.cursor > 0:
            self.text = self.text[: self.cursor - 1] + self.text[self.cursor :]
            self.cursor -= 1
        return True

    def clear(self) -> None:
        self.text = ""
        self.cursor = 0

    def move_cursor(self, delta: int) -> None:
        self.cursor = max(0, min(len(self.text), self.cursor + delta))

    def toggle_shift(self):
        if self.symbols:
            self.symbols = self.shifted = False
        elif self.shifted:
            self.shifted = False
            self.symbols = True
        else:
            self.shifted = True

    def toggle_mode(self) -> None:
        self.mode = "wheel" if self.mode == "grid" else "grid"

    def active_action_index(self) -> int:
        for idx, (_aid, _lbl, c0, c1) in enumerate(ACTION_KEYS):
            if c0 <= self.col <= c1:
                return idx
        return 1

    def move_dpad(self, dx: int, dy: int) -> None:
        if self.mode == "grid":
            if dy != 0:
                self.row = (self.row + dy) % 5
            if dx != 0:
                if self.row < 4:
                    self.col = (self.col + dx) % 10
                else:
                    aidx = (self.active_action_index() + dx) % len(ACTION_KEYS)
                    self.col = ACTION_KEYS[aidx][2]
        else:
            if dx != 0:
                self.drum = (self.drum + dx) % 2
            if dy != 0:
                self.step_wheel(dy)

    def step_wheel(self, delta: int) -> None:
        if self.drum == 0:
            ring = WHEEL_SHIFT if self.shifted else WHEEL_LOWER
            self.char_idx = (self.char_idx + delta) % len(ring)
        else:
            toks = self.tokens()
            if toks:
                self.token_idx = (self.token_idx + delta) % len(toks)

    def activate_primary(self) -> None:
        """Handle 'A' button press in current mode."""
        if self.mode == "grid":
            if self.row < 4:
                grid = grid_for(self)
                ch = grid[self.row][self.col]
                self.insert(ch)
            else:
                aid = ACTION_KEYS[self.active_action_index()][0]
                if aid == "SHIFT":
                    self.toggle_shift()
                elif aid == "SPACE":
                    self.insert(" ")
                elif aid == "BKSP":
                    self.backspace()
                elif aid == "CLEAR":
                    self.clear()
                elif aid == "ENTER":
                    self.submitted = True
                elif aid == "PASTE":
                    clip = self.clipboard_text or read_clipboard()
                    if clip:
                        self.clipboard_text = clip
                        self.insert(clip)
        else:
            if self.drum == 0:
                ring = WHEEL_SHIFT if self.shifted else WHEEL_LOWER
                self.insert(ring[self.char_idx % len(ring)])
            else:
                toks = self.tokens()
                if toks:
                    badge, val = toks[self.token_idx % len(toks)]
                    if badge == "COPY":
                        write_clipboard(self.text)
                        self.clipboard_text = self.text
                    elif badge in ("HIST", "CLIP") and not self.text.strip():
                        self.text = val
                        self.cursor = len(val)
                    else:
                        self.insert(val)


def render_popup(screen: pygame.Surface, state: PopupState) -> None:
    fonts = get_fonts()
    screen.fill(COL_BG)
    pygame.draw.rect(screen, COL_OUTER, (0, 0, POPUP_W, POPUP_H), width=2, border_radius=8)

    # Top header strip
    pygame.draw.rect(screen, COL_HEADER, (2, 2, POPUP_W - 4, 24), border_top_left_radius=7, border_top_right_radius=7)
    mode_title = (
        "ddgr Input · D-Pad Keyboard"
        if state.mode == "grid"
        else "ddgr Input · Retro Thumbwheel"
    )
    screen.blit(fonts["hdr"].render(mode_title, True, COL_GOLD), (10, 4))
    switch_hint = (
        "Select: Thumbwheel  ·  Flag: Enter & Drop"
        if state.mode == "grid"
        else "Select: D-Pad Grid  ·  Flag: Enter & Drop"
    )
    sh_surf = fonts["xs"].render(switch_hint, True, COL_TEAL)
    screen.blit(sh_surf, (POPUP_W - sh_surf.get_width() - 10, 6))

    # Live text input bar
    ibox = pygame.Rect(10, 30, POPUP_W - 20, 32)
    pygame.draw.rect(screen, COL_INPUT_BG, ibox, border_radius=6)
    pygame.draw.rect(screen, COL_TEAL, ibox, width=1, border_radius=6)
    screen.blit(fonts["input"].render(">", True, COL_GOLD), (18, 36))

    if state.text:
        # Keep tail/cursor visible inside 560px text viewport (render \n as ↵ cleanly)
        max_chars = 52
        start = max(0, state.cursor - max_chars + 8)
        vis_before = state.text[start : state.cursor].replace("\n", "↵").replace("\r", "")
        vis_after = state.text[state.cursor : start + max_chars].replace("\n", "↵").replace("\r", "")
        b_surf = fonts["input"].render(vis_before, True, COL_TEXT)
        screen.blit(b_surf, (34, 36))
        cx = 34 + b_surf.get_width()
        pygame.draw.rect(screen, COL_GOLD, (cx, 35, 2, 22))
        if vis_after:
            screen.blit(fonts["input"].render(vis_after, True, COL_TEXT), (cx + 3, 36))
    else:
        clip_hint = ""
        if state.clipboard_text.strip():
            preview = state.clipboard_text.strip().replace("\n", "↵")[:20]
            clip_hint = f" · PST=\"{preview}\""
        placeholder = f"D-Pad + A to type · Start/Flag = Send · B = Close{clip_hint}"
        screen.blit(fonts["xs"].render(placeholder[:68], True, COL_MUTED), (34, 39))
        pygame.draw.rect(screen, COL_GOLD, (34, 35, 2, 22))

    if state.mode == "grid":
        _render_grid(screen, state, fonts)
    else:
        _render_wheel(screen, state, fonts)

    # Bottom controls legend
    pygame.draw.rect(
        screen,
        COL_HEADER,
        (2, POPUP_H - 26, POPUP_W - 4, 24),
        border_bottom_left_radius=7,
        border_bottom_right_radius=7,
    )
    legend = (
        "D-Pad: Move · A: Type · Y: Space · B: Bksp/Close · X: Shift · L/R: Cursor · Flag: Enter"
        if state.mode == "grid"
        else "Up/Dn: Roll · L/R: ±5 (Star+L/R Spin) · Lt/Rt: Drum · A: Add · Y: Space · Flag: Enter"
    )
    screen.blit(fonts["xs"].render(legend, True, COL_MUTED), (10, POPUP_H - 21))


def _render_grid(screen: pygame.Surface, state: PopupState, fonts: dict[str, pygame.font.Font]) -> None:
    grid = grid_for(state)
    x0 = 13
    y0 = 68
    kw = 58
    kh = 34
    gx = 2
    gy = 4

    for r in range(4):
        ry = y0 + r * (kh + gy)
        for c in range(10):
            kx = x0 + c * (kw + gx)
            is_sel = state.row == r and state.col == c
            rect = pygame.Rect(kx, ry, kw, kh)
            pygame.draw.rect(screen, COL_KEY_SEL if is_sel else COL_KEY, rect, border_radius=5)
            pygame.draw.rect(
                screen,
                COL_GOLD if is_sel else COL_BORDER,
                rect,
                width=2 if is_sel else 1,
                border_radius=5,
            )
            ch = grid[r][c]
            fg = COL_KEY_SEL_TXT if is_sel else COL_TEXT
            cs = fonts["key"].render(ch, True, fg)
            screen.blit(cs, (rect.x + (rect.w - cs.get_width()) // 2, rect.y + (rect.h - cs.get_height()) // 2))

    # Row 4 action bar
    ay = y0 + 4 * (kh + gy) + 2
    sel_act = state.active_action_index() if state.row == 4 else -1
    for idx, (aid, label, c0, c1) in enumerate(ACTION_KEYS):
        kx = x0 + c0 * (kw + gx)
        span_w = (c1 - c0 + 1) * kw + (c1 - c0) * gx
        rect = pygame.Rect(kx, ay, span_w, 36)
        is_sel = idx == sel_act

        if is_sel:
            bg = COL_KEY_SEL
            fg = COL_KEY_SEL_TXT
            bcol = COL_GOLD
        elif aid == "ENTER":
            bg = (28, 82, 60)
            fg = COL_GREEN
            bcol = COL_GREEN
        elif aid == "SHIFT" and state.shifted:
            bg = (28, 72, 84)
            fg = COL_TEAL
            bcol = COL_TEAL
        else:
            bg = COL_KEY_ACT
            fg = COL_TEXT
            bcol = COL_BORDER

        pygame.draw.rect(screen, bg, rect, border_radius=6)
        pygame.draw.rect(screen, bcol, rect, width=2 if is_sel else 1, border_radius=6)
        disp = "SHIFT ON" if (aid == "SHIFT" and state.shifted and span_w > 90) else label
        ls = fonts["act"].render(disp, True, fg)
        screen.blit(ls, (rect.x + (rect.w - ls.get_width()) // 2, rect.y + (rect.h - ls.get_height()) // 2))


def _render_wheel(screen: pygame.Surface, state: PopupState, fonts: dict[str, pygame.font.Font]) -> None:
    ring = WHEEL_SHIFT if state.shifted else WHEEL_LOWER
    toks = state.tokens()

    # Left Drum: Contrast-wheel-aligned notched vertical thumbwheel
    left_rect = pygame.Rect(10, 68, 214, 192)
    pygame.draw.rect(screen, COL_PANEL, left_rect, border_radius=7)
    pygame.draw.rect(
        screen,
        COL_GOLD if state.drum == 0 else COL_BORDER,
        left_rect,
        width=2 if state.drum == 0 else 1,
        border_radius=7,
    )

    # Knurled thumbwheel edge ticks along the left bezel (matching physical wheel side)
    wheel_edge = pygame.Rect(14, 74, 18, 180)
    pygame.draw.rect(screen, (18, 25, 38), wheel_edge, border_radius=4)
    phase = (state.char_idx * 5) % 12
    for ny in range(78 + (phase % 6), 250, 10):
        pygame.draw.line(screen, COL_GOLD if state.drum == 0 else COL_NOTCH, (16, ny), (30, ny), 2)

    hdr_l = "CHAR WHEEL (ABC)" if state.shifted else "CHAR WHEEL (abc)"
    screen.blit(fonts["xs"].render(hdr_l, True, COL_GOLD if state.drum == 0 else COL_MUTED), (40, 72))

    center_y = 166
    for offset in (-3, -2, -1, 0, 1, 2, 3):
        idx = (state.char_idx + offset) % len(ring)
        ch = ring[idx]
        disp = "SPACE [ ]" if ch == " " else f"   {ch}   "
        row_y = center_y + offset * 22
        if offset == 0:
            lens = pygame.Rect(38, row_y - 12, 178, 26)
            pygame.draw.rect(screen, COL_KEY_SEL if state.drum == 0 else COL_KEY_ACT, lens, border_radius=5)
            pygame.draw.rect(screen, COL_GOLD, lens, width=1, border_radius=5)
            fg = COL_KEY_SEL_TXT if state.drum == 0 else COL_GOLD
            surf = fonts["wheel_lg"].render(disp.strip() if ch == " " else ch, True, fg)
            screen.blit(surf, (lens.x + (lens.w - surf.get_width()) // 2, lens.y + (lens.h - surf.get_height()) // 2))
        else:
            fade = COL_TEXT if abs(offset) == 1 else COL_MUTED
            label = "[space]" if ch == " " else ch
            surf = fonts["wheel_sm"].render(label, True, fade)
            screen.blit(surf, (127 - surf.get_width() // 2, row_y - 8))

    # Right Drum: Quick Search Words, DuckDuckGo !bangs & Recent History
    right_rect = pygame.Rect(232, 68, 382, 192)
    pygame.draw.rect(screen, COL_PANEL, right_rect, border_radius=7)
    pygame.draw.rect(
        screen,
        COL_GOLD if state.drum == 1 else COL_BORDER,
        right_rect,
        width=2 if state.drum == 1 else 1,
        border_radius=7,
    )
    screen.blit(
        fonts["xs"].render("WORD / !BANG / RECENT HISTORY DRUM", True, COL_GOLD if state.drum == 1 else COL_MUTED),
        (244, 72),
    )

    if toks:
        for offset in (-3, -2, -1, 0, 1, 2, 3):
            tidx = (state.token_idx + offset) % len(toks)
            badge, val = toks[tidx]
            row_y = center_y + offset * 22
            shown = val.replace("\n", "↵").replace("\r", "")[:34]
            if offset == 0:
                lens = pygame.Rect(242, row_y - 12, 362, 26)
                pygame.draw.rect(screen, COL_KEY_SEL if state.drum == 1 else COL_KEY_ACT, lens, border_radius=5)
                pygame.draw.rect(screen, COL_GOLD if state.drum == 1 else COL_TEAL, lens, width=1, border_radius=5)
                fg = COL_KEY_SEL_TXT if state.drum == 1 else COL_TEXT
                tag_fg = COL_KEY_SEL_TXT if state.drum == 1 else (COL_GOLD if badge == "HIST" else COL_TEAL)
                screen.blit(fonts["xs"].render(badge, True, tag_fg), (lens.x + 8, lens.y + 6))
                screen.blit(fonts["token_b"].render(shown, True, fg), (lens.x + 56, lens.y + 4))
            else:
                fade = COL_TEXT if abs(offset) == 1 else COL_MUTED
                tag_col = COL_GOLD if badge == "HIST" else COL_TEAL
                screen.blit(fonts["xs"].render(badge, True, tag_col), (250, row_y - 7))
                screen.blit(fonts["token"].render(shown, True, fade), (298, row_y - 8))


def open_popup_window() -> pygame.Surface:
    if os.environ.get("DISPLAY") and os.environ.get("SDL_VIDEODRIVER") != "dummy":
        os.environ["SDL_VIDEODRIVER"] = "x11"
    os.environ["SDL_VIDEO_WINDOW_POS"] = f"{POPUP_X},{POPUP_Y}"
    os.environ["SDL_VIDEO_X11_WMCLASS"] = "gpi-osk"
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_caption(POPUP_TITLE)
    screen = pygame.display.set_mode((POPUP_W, POPUP_H), pygame.NOFRAME)
    pygame.mouse.set_visible(False)
    return screen


def close_popup_window() -> None:
    _FONTS.clear()
    try:
        pygame.display.quit()
    except Exception:
        pass


def run_popup_on_evdev(
    dev: object,
    initial_mode: str = "grid",
    history_path: Path = Path("/var/lib/gpi-reader/ddgr_history.json"),
    quick_tokens: tuple[str, ...] | None = None,
    record_history: bool = True,
) -> PopupResult:
    """Display the floating popup and process evdev events until Flag submits or B cancels."""
    import evdev  # imported lazily so unit tests can import pure state/render without /dev/input

    assert isinstance(dev, evdev.InputDevice)
    # Drain any stale buffered events before opening
    while select.select([dev.fd], [], [], 0)[0]:
        try:
            for _ in dev.read():
                pass
        except BlockingIOError:
            break

    state = PopupState(
        mode=initial_mode if initial_mode in ("grid", "wheel") else "grid",
        history=load_history(history_path) if record_history else [],
        quick_tokens=quick_tokens if quick_tokens is not None else DEFAULT_QUICK_TOKENS,
        clipboard_text=read_clipboard(),
    )

    screen = open_popup_window()
    dirty = True
    hat_x = 0
    hat_y = 0
    repeat_at = 0.0
    flag_down_at: float | None = None

    try:
        while not (state.submitted or state.cancelled or state.exit_app):
            if dirty:
                render_popup(screen, state)
                pygame.display.flip()
                dirty = False

            # Pump X11 window expose/close events (keep CPU near 0% via select timeout)
            for pev in pygame.event.get():
                if pev.type == pygame.QUIT:
                    state.cancelled = True
                elif pev.type == getattr(pygame, "WINDOWEXPOSED", -1):
                    dirty = True

            now = time.monotonic()
            if flag_down_at is not None and (now - flag_down_at) >= 0.85:
                state.exit_app = True
                break

            if (hat_x != 0 or hat_y != 0) and now >= repeat_at:
                state.move_dpad(hat_x, hat_y)
                repeat_at = now + (0.065 if state.mode == "wheel" and hat_y != 0 else 0.095)
                dirty = True

            timeout = 0.03 if (hat_x != 0 or hat_y != 0 or flag_down_at is not None) else 0.12
            rlist, _, _ = select.select([dev.fd], [], [], timeout)
            if not rlist:
                continue

            for ev in dev.read():
                now = time.monotonic()
                if ev.type == evdev.ecodes.EV_ABS:
                    if ev.code == ABS_HAT0X:
                        nx = -1 if ev.value < 0 else (1 if ev.value > 0 else 0)
                        if nx != hat_x:
                            hat_x = nx
                            if nx != 0:
                                state.move_dpad(nx, 0)
                                repeat_at = now + 0.24
                                dirty = True
                    elif ev.code == ABS_HAT0Y:
                        ny = -1 if ev.value < 0 else (1 if ev.value > 0 else 0)
                        if ny != hat_y:
                            hat_y = ny
                            if ny != 0:
                                state.move_dpad(0, ny)
                                repeat_at = now + 0.22
                                dirty = True

                elif ev.type == evdev.ecodes.EV_KEY:
                    if ev.code == EV_BTN_FLAG:
                        if ev.value == 1:
                            flag_down_at = now
                        elif ev.value == 0 and flag_down_at is not None:
                            held = now - flag_down_at
                            flag_down_at = None
                            if held >= 0.85:
                                state.exit_app = True
                            else:
                                state.submitted = True
                        continue

                    if ev.value != 1:
                        continue

                    if ev.code == EV_BTN_A:
                        state.activate_primary()
                        dirty = True
                    elif ev.code == EV_BTN_B:
                        if not state.backspace():
                            state.cancelled = True
                        dirty = True
                    elif ev.code == EV_BTN_Y:
                        state.insert(" ")
                        dirty = True
                    elif ev.code == EV_BTN_X:
                        state.toggle_shift()
                        dirty = True
                    elif ev.code == EV_BTN_SELECT:
                        state.toggle_mode()
                        dirty = True
                    elif ev.code == EV_BTN_START:
                        state.submitted = True
                    elif ev.code == EV_BTN_L:
                        if state.mode == "wheel":
                            state.step_wheel(-5)
                        else:
                            state.move_cursor(-1)
                        dirty = True
                    elif ev.code == EV_BTN_R:
                        if state.mode == "wheel":
                            state.step_wheel(5)
                        else:
                            state.move_cursor(1)
                        dirty = True
    finally:
        close_popup_window()

    if record_history and state.submitted and state.text.strip():
        save_history(history_path, state.text)

    return PopupResult(
        submitted=state.submitted,
        text=state.text,
        mode=state.mode,
        exit_app=state.exit_app,
    )


def _run_selfcheck(out_dir: Path) -> int:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    out_dir.mkdir(parents=True, exist_ok=True)
    screen = open_popup_window()

    st_grid = PopupState(
        mode="grid",
        text="koine greek ",
        cursor=12,
        row=2,
        col=5,
    )
    render_popup(screen, st_grid)
    pygame.image.save(screen, str(out_dir / "ui-07-ddgr-dpad-keyboard-popup.png"))

    st_wheel = PopupState(
        mode="wheel",
        text="koine ",
        cursor=6,
        drum=0,
        char_idx=7,  # 'g'
        history=["john 1:1 greek", "morphgnt sblgnt", "debian bookworm dpi"],
    )
    render_popup(screen, st_wheel)
    pygame.image.save(screen, str(out_dir / "ui-08-ddgr-retro-thumbwheel-popup.png"))

    close_popup_window()
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--selfcheck":
        raise SystemExit(_run_selfcheck(Path(sys.argv[2])))
    print("Import osk_popup from xterm_gamepad.py or run with --selfcheck <dir>.")

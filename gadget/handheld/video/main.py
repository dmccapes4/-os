#!/usr/bin/env python3
"""Gadget Video — 640x480 Handheld YouTube MP4 Streamer, Search & Offline Player.

Interfaces with https://gadget.dylanmccapes.systems/video (<=640x480p30 H.264/AAC
+faststart MP4 transcoder & HTTP 206 Range server) and fullscreen mpv on GPi Case 2W.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time

PAD_DIR = Path(__file__).resolve().parent.parent / "pad"
if str(PAD_DIR) not in sys.path:
    sys.path.insert(0, str(PAD_DIR))
if "/opt/gpi-pad" not in sys.path and Path("/opt/gpi-pad").is_dir():
    sys.path.insert(0, "/opt/gpi-pad")

from gpi_video import (  # noqa: E402
    VideoEntry,
    canonical_youtube_url,
    delete_local_video,
    download_video_mp4,
    fetch_server_recent,
    format_duration,
    format_size_mb,
    list_local_videos,
    load_video_config,
    merge_library,
    pick_downloads_dir,
    play_video_mpv,
    resolve_mp4_url,
    search_youtube,
    wait_until_ready,
)

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

SCREEN_W = 640
SCREEN_H = 480

# GPi Case 2W (045e:028e xpad) verified js0 button indices on this unit:
BTN_B = 0       # South ("B"): Back / Cancel / Exit
BTN_A = 1       # East  ("A"): Play / Select / Press Key
BTN_X = 2       # North ("X"): Search / Backspace / Delete Local
BTN_Y = 3       # West  ("Y"): Direct ID / Space
BTN_L = 4       # Left shoulder ("L"): Previous Tab
BTN_R = 5       # Right shoulder ("R"): Next Tab
BTN_SELECT = 6  # Select: Refresh / Shift (in keyboard)
BTN_START = 7   # Start: Save Offline MP4 / Submit (in keyboard)
BTN_HOME = 8    # RetroFlag ("Flag"): Return to Main App Launcher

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
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
)

COL_BG = (13, 18, 28)
COL_HEADER = (21, 29, 44)
COL_TAB_BG = (18, 25, 38)
COL_CARD = (25, 34, 52)
COL_CARD_SEL = (36, 52, 78)
COL_INPUT_BG = (10, 14, 22)
COL_KEY = (30, 42, 62)
COL_BORDER = (56, 76, 110)
COL_GOLD = (240, 188, 84)
COL_TEAL = (68, 198, 190)
COL_GREEN = (78, 192, 130)
COL_RED = (236, 92, 92)
COL_TEXT = (238, 242, 249)
COL_MUTED = (148, 165, 194)
COL_DARK = (14, 18, 28)

KB_LOWER: tuple[tuple[str, ...], ...] = (
    ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0"),
    ("q", "w", "e", "r", "t", "y", "u", "i", "o", "p"),
    ("a", "s", "d", "f", "g", "h", "j", "k", "l", "-"),
    ("z", "x", "c", "v", "b", "n", "m", "_", ".", "/"),
)
KB_SHIFT: tuple[tuple[str, ...], ...] = (
    ("!", "@", "#", "$", "%", "^", "&", "*", "(", ")"),
    ("Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P"),
    ("A", "S", "D", "F", "G", "H", "J", "K", "L", "-"),
    ("Z", "X", "C", "V", "B", "N", "M", "_", ":", "?"),
)
KB_ACTIONS: tuple[tuple[str, str, int, int], ...] = (
    ("SHIFT", "SHIFT (Sel)", 0, 1),
    ("SPACE", "SPACE (Y)", 2, 4),
    ("BKSP", "BKSP (X)", 5, 6),
    ("CLEAR", "CLR", 7, 7),
    ("GO", "GO (Start)", 8, 9),
)
SEARCH_CHIPS: tuple[str, ...] = (
    "koine greek ",
    "new testament ",
    "sblgnt ",
    "raspberry pi ",
    "documentary ",
    "lecture ",
)

TABS = ("1. Library & Cloud", "2. YouTube Search", "3. Direct ID / URL")

# Keep Joystick references alive so SDL2 never closes /dev/input/js0 on GC.
_JOYSTICKS: dict[int, pygame.joystick.Joystick] = {}


def pick_font(paths: tuple[str, ...], size: int) -> pygame.font.Font:
    for p in paths:
        if Path(p).is_file():
            return pygame.font.Font(p, size)
    return pygame.font.SysFont("sans", size)


def _sync_joysticks() -> None:
    if not pygame.joystick.get_init():
        return
    for i in range(pygame.joystick.get_count()):
        pad = pygame.joystick.Joystick(i)
        iid = pad.get_instance_id()
        if iid not in _JOYSTICKS:
            pad.init()
            _JOYSTICKS[iid] = pad


def _hat_xy() -> tuple[int, int]:
    for pad in _JOYSTICKS.values():
        if pad.get_numhats() > 0:
            hx, hy = pad.get_hat(0)
            return int(hx), int(-hy)
        if pad.get_numaxes() >= 2:
            ax0 = pad.get_axis(0)
            ax1 = pad.get_axis(1)
            dx = -1 if ax0 < -0.55 else (1 if ax0 > 0.55 else 0)
            dy = -1 if ax1 < -0.55 else (1 if ax1 > 0.55 else 0)
            return dx, dy
    return 0, 0


def init_display() -> pygame.Surface:
    pygame.display.init()
    pygame.font.init()
    pygame.joystick.init()
    _JOYSTICKS.clear()
    _sync_joysticks()
    pygame.mouse.set_visible(False)
    flags = pygame.FULLSCREEN if os.environ.get("DISPLAY") else 0
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)
    pygame.display.set_caption("Gadget Video Player")
    return screen


def free_disk_gb(path: Path) -> str:
    try:
        usage = shutil.disk_usage(path)
        return f"{usage.free / (1024 ** 3):.1f} GB free"
    except OSError:
        return ""


def ellipsize(font: pygame.font.Font, text: str, max_w: int) -> str:
    if font.size(text)[0] <= max_w:
        return text
    out = text
    while len(out) > 4 and font.size(out + "...")[0] > max_w:
        out = out[:-1]
    return out + "..."


class GadgetVideoApp:
    def __init__(self) -> None:
        self.server_url, self.token = load_video_config()
        self.downloads_dir = pick_downloads_dir()
        self.history_path = self.downloads_dir.parent / "history.json"

        self.f_title = pick_font(UI_BOLD, 17)
        self.f_card = pick_font(UI_BOLD, 15)
        self.f_sub = pick_font(UI_SANS, 13)
        self.f_xs = pick_font(UI_SANS, 12)
        self.f_mono = pick_font(UI_MONO, 13)
        self.f_key = pick_font(UI_MONO, 15)

        self.tab_idx = 0
        self.library_items: list[VideoEntry] = []
        self.search_items: list[VideoEntry] = []
        self.recent_ids: list[VideoEntry] = self._load_recent_ids()
        self.cursors = [0, 0, 0]

        self.last_query = ""
        self.server_online = False
        self.status_msg = "A: Stream/Play  ·  Start: Save MP4  ·  L/R: Switch Tab  ·  B: Launcher"
        self.status_is_err = False

    def _load_recent_ids(self) -> list[VideoEntry]:
        if not self.history_path.is_file():
            return []
        try:
            rows = json.loads(self.history_path.read_text(encoding="utf-8"))
            out: list[VideoEntry] = []
            for r in rows[:20]:
                if isinstance(r, dict) and r.get("video_id"):
                    out.append(
                        VideoEntry(
                            video_id=str(r["video_id"]),
                            title=str(r.get("title") or r["video_id"]),
                            duration=float(r.get("duration") or 0.0),
                            status="remote",
                            youtube_url=f"https://www.youtube.com/watch?v={r['video_id']}",
                        )
                    )
            return out
        except Exception:
            return []

    def _record_recent(self, entry: VideoEntry) -> None:
        kept = [it for it in self.recent_ids if it.video_id != entry.video_id]
        kept.insert(
            0,
            VideoEntry(
                video_id=entry.video_id,
                title=entry.display_title,
                duration=entry.duration,
                status="remote",
                youtube_url=f"https://www.youtube.com/watch?v={entry.video_id}",
            ),
        )
        self.recent_ids = kept[:20]
        try:
            self.history_path.parent.mkdir(parents=True, exist_ok=True)
            payload = [
                {"video_id": it.video_id, "title": it.display_title, "duration": it.duration}
                for it in self.recent_ids
            ]
            self.history_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError:
            pass

    def refresh_library(self) -> None:
        local_items = list_local_videos(self.downloads_dir)
        try:
            server_items = fetch_server_recent(base_url=self.server_url, token=self.token, timeout=6.0)
            self.server_online = True
        except Exception as exc:
            server_items = []
            self.server_online = False
            self.set_status(f"Offline mode ({len(local_items)} saved): {exc}", err=False)

        self.library_items = merge_library(server_items, local_items)
        self._annotate_local_and_cloud(self.search_items)
        self._annotate_local_and_cloud(self.recent_ids)
        if self.library_items:
            self.cursors[0] = min(self.cursors[0], len(self.library_items) - 1)
        else:
            self.cursors[0] = 0
        if self.server_online:
            self.set_status(
                f"Ready: {len(server_items)} on server · {len(local_items)} saved offline.",
                err=False,
            )

    def _annotate_local_and_cloud(self, items: list[VideoEntry]) -> None:
        by_id = {it.video_id: it for it in self.library_items}
        for item in items:
            known = by_id.get(item.video_id)
            if known is not None:
                item.local_path = known.local_path
                if known.mp4_url:
                    item.mp4_url = known.mp4_url
                    item.status = "ready"
                if known.size_bytes and not item.size_bytes:
                    item.size_bytes = known.size_bytes
                if known.width and not item.width:
                    item.width = known.width
                    item.height = known.height
            else:
                mp4_file = self.downloads_dir / f"{item.video_id}.mp4"
                item.local_path = str(mp4_file) if mp4_file.is_file() else ""

    def set_status(self, msg: str, err: bool = False) -> None:
        self.status_msg = msg
        self.status_is_err = err

    def active_list(self) -> list[VideoEntry]:
        if self.tab_idx == 0:
            return self.library_items
        if self.tab_idx == 1:
            return self.search_items
        return self.recent_ids

    # --- Drawing ---

    def render_main(self, screen: pygame.Surface) -> None:
        screen.fill(COL_BG)

        # Header bar
        pygame.draw.rect(screen, COL_HEADER, (0, 0, SCREEN_W, 36))
        pygame.draw.line(screen, COL_BORDER, (0, 36), (SCREEN_W, 36), 1)
        screen.blit(self.f_title.render("Gadget Video · 640x480 MP4", True, COL_TEXT), (12, 7))

        srv_badge = "CLOUD OK" if self.server_online else "LOCAL ONLY"
        right_txt = f"{srv_badge}  ·  {free_disk_gb(self.downloads_dir)}"
        r_surf = self.f_xs.render(right_txt, True, COL_TEAL if self.server_online else COL_GOLD)
        screen.blit(r_surf, (SCREEN_W - r_surf.get_width() - 12, 11))

        # Tab strip (L / R shoulders)
        pygame.draw.rect(screen, COL_TAB_BG, (0, 37, SCREEN_W, 32))
        pygame.draw.line(screen, COL_BORDER, (0, 69), (SCREEN_W, 69), 1)
        tab_w = (SCREEN_W - 24) // 3
        for i, label in enumerate(TABS):
            rx = 12 + i * tab_w
            is_tab = i == self.tab_idx
            t_rect = pygame.Rect(rx + 2, 41, tab_w - 4, 24)
            pygame.draw.rect(screen, COL_GOLD if is_tab else COL_CARD, t_rect, border_radius=5)
            t_surf = self.f_xs.render(label, True, COL_DARK if is_tab else COL_MUTED)
            screen.blit(
                t_surf,
                (t_rect.x + (t_rect.w - t_surf.get_width()) // 2, t_rect.y + 4),
            )

        # Sub-banner for Search / Direct URL tabs
        list_top = 76
        if self.tab_idx == 1:
            bar = pygame.Rect(14, 75, SCREEN_W - 28, 28)
            pygame.draw.rect(screen, COL_INPUT_BG, bar, border_radius=5)
            pygame.draw.rect(screen, COL_BORDER, bar, width=1, border_radius=5)
            q_txt = f"Query: {self.last_query}" if self.last_query else "Press X or A to search YouTube by topic or keywords..."
            screen.blit(self.f_sub.render(ellipsize(self.f_sub, q_txt, bar.w - 110), True, COL_TEXT if self.last_query else COL_MUTED), (bar.x + 10, bar.y + 5))
            hint = self.f_xs.render("[X] Search", True, COL_GOLD)
            screen.blit(hint, (bar.right - hint.get_width() - 10, bar.y + 6))
            list_top = 109
        elif self.tab_idx == 2:
            bar = pygame.Rect(14, 75, SCREEN_W - 28, 28)
            pygame.draw.rect(screen, COL_INPUT_BG, bar, border_radius=5)
            pygame.draw.rect(screen, COL_BORDER, bar, width=1, border_radius=5)
            screen.blit(
                self.f_sub.render("Press Y or A to enter an 11-char YouTube ID or URL", True, COL_GOLD),
                (bar.x + 10, bar.y + 5),
            )
            list_top = 109

        items = self.active_list()
        cur = self.cursors[self.tab_idx]
        avail_h = (SCREEN_H - 48) - list_top
        card_h = 56
        gap = 6
        per_page = max(1, avail_h // (card_h + gap))

        if not items:
            empty_box = pygame.Rect(24, list_top + 24, SCREEN_W - 48, 120)
            pygame.draw.rect(screen, COL_CARD, empty_box, border_radius=8)
            pygame.draw.rect(screen, COL_BORDER, empty_box, width=1, border_radius=8)
            if self.tab_idx == 0:
                msg1 = "No cached or saved videos yet."
                msg2 = "Press R for YouTube Search, Y to enter a Video ID, or Select to refresh."
            elif self.tab_idx == 1:
                msg1 = "Search YouTube for lectures, Koine readings, or clips."
                msg2 = "Press A or X to open the D-Pad Keyboard & Quick Chips."
            else:
                msg1 = "Direct YouTube URL / 11-Character Video ID"
                msg2 = "Press A or Y to type an ID (e.g. jNQXAC9IVRw) and stream via mpv."
            s1 = self.f_card.render(msg1, True, COL_GOLD)
            s2 = self.f_sub.render(msg2, True, COL_MUTED)
            screen.blit(s1, (empty_box.x + (empty_box.w - s1.get_width()) // 2, empty_box.y + 34))
            screen.blit(s2, (empty_box.x + (empty_box.w - s2.get_width()) // 2, empty_box.y + 66))
        else:
            start = max(0, min(cur - per_page // 2, max(0, len(items) - per_page)))
            visible = items[start : start + per_page]
            y = list_top
            for off, item in enumerate(visible):
                idx = start + off
                is_sel = idx == cur
                rect = pygame.Rect(14, y, SCREEN_W - 28, card_h)
                pygame.draw.rect(screen, COL_CARD_SEL if is_sel else COL_CARD, rect, border_radius=7)
                pygame.draw.rect(
                    screen,
                    COL_GOLD if is_sel else COL_BORDER,
                    rect,
                    width=2 if is_sel else 1,
                    border_radius=7,
                )

                # Right badge (SAVED / CLOUD / TRANSCODE)
                has_local = bool(item.local_path and Path(item.local_path).is_file())
                has_cloud = bool(item.mp4_url or item.status == "ready")
                if has_local and has_cloud:
                    b_txt, b_col = "SAVED+CLOUD", COL_GREEN
                elif has_local:
                    b_txt, b_col = "SAVED MP4", COL_GREEN
                elif has_cloud:
                    b_txt, b_col = "CLOUD READY", COL_TEAL
                else:
                    b_txt, b_col = "YOUTUBE", COL_GOLD

                b_surf = self.f_xs.render(b_txt, True, COL_DARK)
                b_rect = pygame.Rect(rect.right - b_surf.get_width() - 18, rect.y + 8, b_surf.get_width() + 10, 18)
                pygame.draw.rect(screen, b_col, b_rect, border_radius=4)
                screen.blit(b_surf, (b_rect.x + 5, b_rect.y + 1))

                title_max = b_rect.x - (rect.x + 12) - 8
                t_str = ellipsize(self.f_card, item.display_title, title_max)
                screen.blit(
                    self.f_card.render(t_str, True, COL_GOLD if is_sel else COL_TEXT),
                    (rect.x + 12, rect.y + 7),
                )

                meta_parts = [format_duration(item.duration)]
                if item.width and item.height:
                    meta_parts.append(f"{item.width}x{item.height}")
                sz_str = format_size_mb(item.size_bytes)
                if sz_str:
                    meta_parts.append(sz_str)
                if item.channel:
                    meta_parts.append(item.channel[:24])
                meta_parts.append(item.video_id)
                meta_line = "  ·  ".join(meta_parts)
                screen.blit(
                    self.f_xs.render(ellipsize(self.f_xs, meta_line, rect.w - 24), True, COL_TEXT if is_sel else COL_MUTED),
                    (rect.x + 12, rect.y + 32),
                )
                y += card_h + gap

        # Bottom status + controls bar
        pygame.draw.rect(screen, COL_HEADER, (0, SCREEN_H - 46, SCREEN_W, 46))
        pygame.draw.line(screen, COL_BORDER, (0, SCREEN_H - 46), (SCREEN_W, SCREEN_H - 46), 1)
        st_col = COL_RED if self.status_is_err else COL_GREEN
        screen.blit(self.f_sub.render(ellipsize(self.f_sub, self.status_msg, SCREEN_W - 24), True, st_col), (12, SCREEN_H - 41))
        if self.tab_idx == 0:
            legend = "A: Play · Start: Save MP4 · X: Del Local · Y: ID · Sel: Refresh · L/R: Tab · B: Exit"
        elif self.tab_idx == 1:
            legend = "A: Stream · Start: Save MP4 · X: New Search · Y: Enter ID · L/R: Tab · B: Exit"
        else:
            legend = "A: Stream · Start: Save MP4 · Y: Type ID/URL · L/R: Tab · B/Flag: Exit"
        screen.blit(self.f_xs.render(legend, True, COL_MUTED), (12, SCREEN_H - 20))

    # --- Fullscreen 640x480 D-Pad Keyboard Modal ---

    def prompt_keyboard(self, screen: pygame.Surface, heading: str, initial: str = "", show_chips: bool = True) -> str | None:
        buf = initial
        shift = False
        row = 2 if show_chips else 1  # Row 0 = chips (if show_chips), 1..4 = keys, 5 = actions
        col = 3
        min_row = 0 if show_chips else 1
        hat_prev = (0, 0)
        hat_next = 0
        clock = pygame.time.Clock()

        while True:
            now = pygame.time.get_ticks()
            hx, hy = _hat_xy()
            if (hx, hy) != (0, 0):
                if (hx, hy) != hat_prev or now >= hat_next:
                    if hy != 0:
                        row = max(min_row, min(5, row + hy))
                        if row == 0:
                            col = min(col, len(SEARCH_CHIPS) - 1)
                    if hx != 0:
                        if row == 0:
                            col = (col + hx) % len(SEARCH_CHIPS)
                        elif row == 5:
                            act_idx = self._action_index(col)
                            act_idx = (act_idx + hx) % len(KB_ACTIONS)
                            col = KB_ACTIONS[act_idx][2]
                        else:
                            col = (col + hx) % 10
                    hat_next = now + (250 if (hx, hy) != hat_prev else 95)
            hat_prev = (hx, hy)

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    return None
                if ev.type == pygame.JOYDEVICEADDED:
                    _sync_joysticks()
                elif ev.type == pygame.JOYBUTTONDOWN:
                    if ev.button in (BTN_B, BTN_HOME):
                        return None
                    if ev.button == BTN_SELECT:
                        shift = not shift
                    elif ev.button == BTN_X:
                        buf = buf[:-1]
                    elif ev.button == BTN_Y:
                        buf += " "
                    elif ev.button == BTN_START:
                        if buf.strip():
                            return buf.strip()
                    elif ev.button == BTN_A:
                        res = self._activate_kb_cell(row, col, buf, shift)
                        if res[2]:
                            return buf.strip() if buf.strip() else None
                        buf, shift = res[0], res[1]
                elif ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        return None
                    if ev.key == pygame.K_RETURN and buf.strip():
                        return buf.strip()
                    if ev.key == pygame.K_BACKSPACE:
                        buf = buf[:-1]
                    elif ev.unicode and ev.unicode.isprintable():
                        buf += ev.unicode

            self._draw_keyboard(screen, heading, buf, shift, row, col, show_chips)
            pygame.display.flip()
            clock.tick(28)

    @staticmethod
    def _action_index(col: int) -> int:
        for idx, (_, _, c0, c1) in enumerate(KB_ACTIONS):
            if c0 <= col <= c1:
                return idx
        return 0

    def _activate_kb_cell(self, row: int, col: int, buf: str, shift: bool) -> tuple[str, bool, bool]:
        if row == 0:
            chip = SEARCH_CHIPS[min(col, len(SEARCH_CHIPS) - 1)]
            return buf + chip, shift, False
        if 1 <= row <= 4:
            grid = KB_SHIFT if shift else KB_LOWER
            ch = grid[row - 1][col]
            return buf + ch, False, False
        act_id = KB_ACTIONS[self._action_index(col)][0]
        if act_id == "SHIFT":
            return buf, not shift, False
        if act_id == "SPACE":
            return buf + " ", shift, False
        if act_id == "BKSP":
            return buf[:-1], shift, False
        if act_id == "CLEAR":
            return "", shift, False
        if act_id == "GO":
            return buf, shift, True
        return buf, shift, False

    def _draw_keyboard(
        self,
        screen: pygame.Surface,
        heading: str,
        buf: str,
        shift: bool,
        sel_row: int,
        sel_col: int,
        show_chips: bool,
    ) -> None:
        screen.fill(COL_BG)
        pygame.draw.rect(screen, COL_HEADER, (0, 0, SCREEN_W, 38))
        pygame.draw.line(screen, COL_BORDER, (0, 38), (SCREEN_W, 38), 1)
        screen.blit(self.f_title.render(heading, True, COL_GOLD), (14, 8))
        case_lbl = "SHIFT: UPPER/SYM" if shift else "shift: lower"
        c_surf = self.f_xs.render(case_lbl, True, COL_TEAL if shift else COL_MUTED)
        screen.blit(c_surf, (SCREEN_W - c_surf.get_width() - 14, 12))

        # Input field
        inp = pygame.Rect(14, 48, SCREEN_W - 28, 38)
        pygame.draw.rect(screen, COL_INPUT_BG, inp, border_radius=6)
        pygame.draw.rect(screen, COL_GOLD, inp, width=2, border_radius=6)
        shown = buf + "_"
        if self.f_mono.size(shown)[0] > inp.w - 20:
            while len(shown) > 6 and self.f_mono.size("..." + shown)[0] > inp.w - 20:
                shown = shown[1:]
            shown = "..." + shown
        screen.blit(self.f_mono.render(shown, True, COL_TEXT), (inp.x + 10, inp.y + 10))

        y = 96
        if show_chips:
            chip_w = (SCREEN_W - 28 - 5 * 6) // 6
            for i, chip in enumerate(SEARCH_CHIPS):
                r = pygame.Rect(14 + i * (chip_w + 6), y, chip_w, 28)
                is_s = sel_row == 0 and i == sel_col
                pygame.draw.rect(screen, COL_GOLD if is_s else COL_CARD, r, border_radius=5)
                pygame.draw.rect(screen, COL_GOLD if is_s else COL_BORDER, r, width=1, border_radius=5)
                cs = self.f_xs.render(chip.strip(), True, COL_DARK if is_s else COL_TEAL)
                screen.blit(cs, (r.x + (r.w - cs.get_width()) // 2, r.y + 6))
            y += 38

        grid = KB_SHIFT if shift else KB_LOWER
        key_w = 57
        key_gap = 4
        key_h = 46 if show_chips else 52
        for r_idx in range(4):
            for c_idx in range(10):
                rx = 16 + c_idx * (key_w + key_gap)
                ry = y + r_idx * (key_h + 6)
                kr = pygame.Rect(rx, ry, key_w, key_h)
                is_s = sel_row == (r_idx + 1) and sel_col == c_idx
                pygame.draw.rect(screen, COL_GOLD if is_s else COL_KEY, kr, border_radius=6)
                pygame.draw.rect(screen, COL_GOLD if is_s else COL_BORDER, kr, width=1, border_radius=6)
                ks = self.f_key.render(grid[r_idx][c_idx], True, COL_DARK if is_s else COL_TEXT)
                screen.blit(ks, (kr.x + (kr.w - ks.get_width()) // 2, kr.y + (kr.h - ks.get_height()) // 2))

        ay = y + 4 * (key_h + 6) + 2
        sel_act = self._action_index(sel_col) if sel_row == 5 else -1
        for idx, (act_id, label, c0, c1) in enumerate(KB_ACTIONS):
            rx = 16 + c0 * (key_w + key_gap)
            rw = (c1 - c0 + 1) * key_w + (c1 - c0) * key_gap
            ar = pygame.Rect(rx, ay, rw, 42)
            is_s = idx == sel_act
            fill = COL_GOLD if is_s else (COL_CARD_SEL if act_id == "GO" else COL_CARD)
            pygame.draw.rect(screen, fill, ar, border_radius=6)
            pygame.draw.rect(screen, COL_GOLD if (is_s or act_id == "GO") else COL_BORDER, ar, width=1, border_radius=6)
            ts = self.f_xs.render(label, True, COL_DARK if is_s else (COL_GOLD if act_id == "GO" else COL_TEXT))
            screen.blit(ts, (ar.x + (ar.w - ts.get_width()) // 2, ar.y + 13))

        pygame.draw.rect(screen, COL_HEADER, (0, SCREEN_H - 32, SCREEN_W, 32))
        screen.blit(
            self.f_xs.render(
                "A: Type · Y: Space · X: Backspace · Select: Shift · Start: Submit · B: Cancel",
                True,
                COL_MUTED,
            ),
            (14, SCREEN_H - 23),
        )

    # --- Async Backend Worker Modal (Transcode / Search / Offline Download) ---

    def _run_cancelable_task(
        self,
        screen: pygame.Surface,
        heading: str,
        worker_fn,
    ):
        state: dict[str, object] = {
            "done": False,
            "result": None,
            "error": None,
            "line1": "Contacting gadget.dylanmccapes.systems/video ...",
            "line2": "",
            "progress": -1.0,
            "cancel": False,
        }

        def _runner() -> None:
            try:
                state["result"] = worker_fn(state)
            except BaseException as exc:  # noqa: BLE001
                state["error"] = exc
            finally:
                state["done"] = True

        t = threading.Thread(target=_runner, daemon=True)
        t.start()
        clock = pygame.time.Clock()
        t0 = time.monotonic()

        while not state["done"]:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    state["cancel"] = True
                elif ev.type == pygame.JOYBUTTONDOWN and ev.button in (BTN_B, BTN_HOME):
                    state["cancel"] = True
                elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                    state["cancel"] = True

            screen.fill(COL_BG)
            box = pygame.Rect(44, 118, SCREEN_W - 88, 236)
            pygame.draw.rect(screen, COL_CARD, box, border_radius=10)
            pygame.draw.rect(screen, COL_GOLD, box, width=2, border_radius=10)

            screen.blit(self.f_title.render(heading, True, COL_GOLD), (box.x + 20, box.y + 18))
            elapsed = time.monotonic() - t0
            el_s = self.f_xs.render(f"{elapsed:0.1f}s", True, COL_TEAL)
            screen.blit(el_s, (box.right - el_s.get_width() - 20, box.y + 22))

            l1 = ellipsize(self.f_card, str(state.get("line1") or ""), box.w - 40)
            l2 = ellipsize(self.f_sub, str(state.get("line2") or ""), box.w - 40)
            screen.blit(self.f_card.render(l1, True, COL_TEXT), (box.x + 20, box.y + 62))
            screen.blit(self.f_sub.render(l2, True, COL_MUTED), (box.x + 20, box.y + 92))

            bar_bg = pygame.Rect(box.x + 20, box.y + 132, box.w - 40, 20)
            pygame.draw.rect(screen, COL_INPUT_BG, bar_bg, border_radius=6)
            prog = float(state.get("progress") or -1.0)
            if 0.0 <= prog <= 1.0:
                fill_w = max(6, int((bar_bg.w - 4) * prog))
                pygame.draw.rect(screen, COL_GREEN, (bar_bg.x + 2, bar_bg.y + 2, fill_w, bar_bg.h - 4), border_radius=5)
            else:
                pulse_w = 110
                span = bar_bg.w - 4 - pulse_w
                px = int((math.sin_approx(elapsed * 2.6) * 0.5 + 0.5) * span)
                pygame.draw.rect(screen, COL_TEAL, (bar_bg.x + 2 + px, bar_bg.y + 2, pulse_w, bar_bg.h - 4), border_radius=5)
            pygame.draw.rect(screen, COL_BORDER, bar_bg, width=1, border_radius=6)

            screen.blit(
                self.f_xs.render("mpv Controls: A/Start Pause · D-Pad Seek · L/R Speed · X 4:3 · B/Flag Exit", True, COL_TEAL),
                (box.x + 20, box.y + 168),
            )
            screen.blit(
                self.f_xs.render("Press B to cancel waiting", True, COL_MUTED),
                (box.x + 20, box.y + 196),
            )
            pygame.display.flip()
            clock.tick(24)

        if state["error"] is not None:
            raise state["error"]  # type: ignore[misc]
        return state["result"]

    # --- Actions ---

    def action_play_entry(self, screen: pygame.Surface, entry: VideoEntry) -> pygame.Surface:
        local_file = Path(entry.local_path) if entry.local_path else (self.downloads_dir / f"{entry.video_id}.mp4")
        if local_file.is_file():
            self._record_recent(entry)
            return self._launch_mpv_fullscreen(str(local_file), entry.display_title, token="")

        def _prep_worker(st: dict[str, object]) -> VideoEntry:
            def _tick(cur_e: VideoEntry, el: float) -> None:
                stage = cur_e.status.upper()
                st["line1"] = cur_e.display_title
                st["line2"] = f"Stage: {stage}  ·  <=640x480 H.264/AAC +faststart ({el:0.1f}s)"

            return wait_until_ready(
                entry.video_id,
                base_url=self.server_url,
                token=self.token,
                on_tick=_tick,
                should_cancel=lambda: bool(st.get("cancel")),
            )

        try:
            ready: VideoEntry = self._run_cancelable_task(screen, "Preparing Stream on Server", _prep_worker)
        except InterruptedError:
            self.set_status("Stream cancelled.", err=False)
            return screen
        except Exception as exc:
            self.set_status(f"Stream error: {exc}", err=True)
            return screen

        self._record_recent(ready)
        stream_url = resolve_mp4_url(ready, base_url=self.server_url, token=self.token)
        screen = self._launch_mpv_fullscreen(stream_url, ready.display_title, token=self.token)
        self.refresh_library()
        return screen

    def action_save_offline(self, screen: pygame.Surface, entry: VideoEntry) -> None:
        dest = self.downloads_dir / f"{entry.video_id}.mp4"

        def _dl_worker(st: dict[str, object]) -> Path:
            def _tick(cur_e: VideoEntry, el: float) -> None:
                st["line1"] = cur_e.display_title
                st["line2"] = f"Server {cur_e.status.upper()} ({el:0.1f}s)"

            ready = wait_until_ready(
                entry.video_id,
                base_url=self.server_url,
                token=self.token,
                on_tick=_tick,
                should_cancel=lambda: bool(st.get("cancel")),
            )

            def _prog(done_b: int, total_b: int) -> None:
                st["line1"] = ready.display_title
                if total_b > 0:
                    st["progress"] = min(1.0, done_b / total_b)
                    st["line2"] = f"Saving MP4: {format_size_mb(done_b)} / {format_size_mb(total_b)}"
                else:
                    st["line2"] = f"Saving MP4: {format_size_mb(done_b)}"

            return download_video_mp4(
                ready,
                dest,
                base_url=self.server_url,
                token=self.token,
                on_progress=_prog,
                should_cancel=lambda: bool(st.get("cancel")),
            )

        try:
            saved_path: Path = self._run_cancelable_task(screen, "Saving Offline MP4 to SD Card", _dl_worker)
            self.refresh_library()
            self.set_status(f"Saved offline: {saved_path.name} ({format_size_mb(saved_path.stat().st_size)})")
        except InterruptedError:
            self.set_status("Download cancelled.", err=False)
        except Exception as exc:
            self.set_status(f"Save failed: {exc}", err=True)

    def action_search_youtube(self, screen: pygame.Surface) -> None:
        query = self.prompt_keyboard(screen, "YouTube Search (D-Pad + Quick Chips)", self.last_query, show_chips=True)
        if not query:
            return
        self.last_query = query
        self.tab_idx = 1

        def _search_worker(st: dict[str, object]) -> list[VideoEntry]:
            st["line1"] = f"Searching YouTube for: {query}"
            st["line2"] = "Filtering for playable 11-character YouTube video IDs..."
            return search_youtube(query, max_results=14)

        try:
            hits: list[VideoEntry] = self._run_cancelable_task(screen, "Searching YouTube", _search_worker)
            self.search_items = hits
            self._annotate_local_and_cloud(self.search_items)
            self.cursors[1] = 0
            if hits:
                self.set_status(f"Found {len(hits)} videos for '{query}'. Press A to stream or Start to save.")
            else:
                self.set_status(f"No playable videos found for '{query}'.", err=True)
        except Exception as exc:
            self.set_status(f"Search error: {exc}", err=True)

    def action_direct_id(self, screen: pygame.Surface) -> pygame.Surface:
        raw = self.prompt_keyboard(
            screen,
            "Enter YouTube 11-Char ID or URL (Select = Shift)",
            "",
            show_chips=False,
        )
        if not raw:
            return screen
        try:
            vid, yt_url = canonical_youtube_url(raw)
        except ValueError as exc:
            self.set_status(str(exc), err=True)
            return screen

        entry = VideoEntry(video_id=vid, title=f"YouTube [{vid}]", status="remote", youtube_url=yt_url)
        return self.action_play_entry(screen, entry)

    def _launch_mpv_fullscreen(self, source: str, title: str, token: str) -> pygame.Surface:
        _JOYSTICKS.clear()
        pygame.joystick.quit()
        pygame.display.quit()
        rc = 0
        err_txt = ""
        try:
            rc = play_video_mpv(source, title=title, token=token)
        except Exception as exc:
            err_txt = str(exc)
        screen = init_display()
        pygame.event.clear()
        if err_txt:
            self.set_status(f"Player error: {err_txt}", err=True)
        elif rc == 0:
            self.set_status(f"Finished: {title}")
        else:
            self.set_status(f"Player exited ({rc}): {title}", err=True)
        return screen


class math:  # tiny helper to avoid extra import overhead if not needed
    @staticmethod
    def sin_approx(x: float) -> float:
        import math as _m

        return _m.sin(x)


def run_selfcheck(out_png: Path) -> int:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    screen = init_display()
    app = GadgetVideoApp()
    app.refresh_library()
    if not app.library_items:
        app.server_online = True
        app.library_items = [
            VideoEntry(
                video_id="jNQXAC9IVRw",
                title="Me at the zoo",
                status="ready",
                duration=19.06,
                width=320,
                height=240,
                size_bytes=744413,
                mp4_url="/video/files/jNQXAC9IVRw.mp4",
            )
        ]
    app.render_main(screen)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(screen, str(out_png))
    pygame.quit()
    return 0


def main() -> int:
    if "--selfcheck" in sys.argv:
        idx = sys.argv.index("--selfcheck") + 1
        return run_selfcheck(Path(sys.argv[idx]))

    screen = init_display()
    app = GadgetVideoApp()
    app.refresh_library()

    hat_prev = (0, 0)
    hat_next = 0
    dirty = True
    clock = pygame.time.Clock()

    while True:
        now = pygame.time.get_ticks()
        hx, hy = _hat_xy()
        items = app.active_list()
        if hy != 0 and items:
            if (hx, hy) != hat_prev or now >= hat_next:
                app.cursors[app.tab_idx] = (app.cursors[app.tab_idx] + hy) % len(items)
                hat_next = now + (260 if (hx, hy) != hat_prev else 100)
                dirty = True
        hat_prev = (hx, hy)

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit()
                return 0
            if ev.type == pygame.JOYDEVICEADDED:
                _sync_joysticks()
                dirty = True
            elif ev.type == pygame.JOYBUTTONDOWN:
                if ev.button in (BTN_B, BTN_HOME):
                    pygame.quit()
                    return 0
                if ev.button == BTN_L:
                    app.tab_idx = (app.tab_idx - 1) % len(TABS)
                    dirty = True
                elif ev.button == BTN_R:
                    app.tab_idx = (app.tab_idx + 1) % len(TABS)
                    dirty = True
                elif ev.button == BTN_SELECT:
                    app.refresh_library()
                    dirty = True
                elif ev.button == BTN_Y:
                    app.tab_idx = 2
                    screen = app.action_direct_id(screen)
                    dirty = True
                elif ev.button == BTN_X:
                    if app.tab_idx == 0 and items:
                        sel = items[app.cursors[0]]
                        if sel.local_path and Path(sel.local_path).is_file():
                            delete_local_video(sel.video_id, app.downloads_dir)
                            app.refresh_library()
                            app.set_status(f"Removed local copy of {sel.display_title}.")
                        else:
                            app.action_search_youtube(screen)
                    else:
                        app.action_search_youtube(screen)
                    dirty = True
                elif ev.button == BTN_START:
                    if items:
                        app.action_save_offline(screen, items[app.cursors[app.tab_idx]])
                    elif app.tab_idx == 1:
                        app.action_search_youtube(screen)
                    elif app.tab_idx == 2:
                        screen = app.action_direct_id(screen)
                    dirty = True
                elif ev.button == BTN_A:
                    if items:
                        screen = app.action_play_entry(screen, items[app.cursors[app.tab_idx]])
                    elif app.tab_idx == 1:
                        app.action_search_youtube(screen)
                    elif app.tab_idx == 2:
                        screen = app.action_direct_id(screen)
                    else:
                        app.refresh_library()
                    dirty = True
            elif ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_ESCAPE, pygame.K_q):
                    pygame.quit()
                    return 0
                if ev.key == pygame.K_LEFT:
                    app.tab_idx = (app.tab_idx - 1) % len(TABS)
                    dirty = True
                elif ev.key == pygame.K_RIGHT:
                    app.tab_idx = (app.tab_idx + 1) % len(TABS)
                    dirty = True
                elif ev.key == pygame.K_UP and items:
                    app.cursors[app.tab_idx] = (app.cursors[app.tab_idx] - 1) % len(items)
                    dirty = True
                elif ev.key == pygame.K_DOWN and items:
                    app.cursors[app.tab_idx] = (app.cursors[app.tab_idx] + 1) % len(items)
                    dirty = True
                elif ev.key == pygame.K_s:
                    app.action_search_youtube(screen)
                    dirty = True
                elif ev.key == pygame.K_RETURN and items:
                    screen = app.action_play_entry(screen, items[app.cursors[app.tab_idx]])
                    dirty = True

        if dirty:
            app.render_main(screen)
            pygame.display.flip()
            dirty = False
        clock.tick(24)


if __name__ == "__main__":
    raise SystemExit(main())

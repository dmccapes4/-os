"""Pygame UI renderer for Ottentos Polytonic Editor v0.2:
- 2-row Top Toolbar (Copy All / Copy Section / Pick Words, Cursor CHAR/WORD, TTL, ElevenLabs+Lex, Mic, Compose/NumLock)
- Editor Canvas with Word/Char cursor highlights, Section Start/End highlights, Picked Word numbered badges, & Inverted Compose Cell
- Right Panel with Dual Tabs:
    1) Study Feed (Fuzzy Search Bar + Newest-First Vertical Scroll List with inline Play & Modal click)
    2) 3x3 Breath x Cadence Lattice HUD
- Full-Detail Modal with clickable ElevenLabs / TTL / Mic audio buttons, Ancient & Koine grammar, MorphGNT, and Logeion lexica.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import pygame

from buffer import TextBuffer, WordSpan
from state_machine import OttentosStateMachine
from study_store import StudyEntry, StudyStore
from validator import MatrixValidator

MONO_FONT_CANDIDATES = (
    "/usr/share/fonts/opentype/fira/FiraMono-Regular.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
)
UI_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/opentype/fira/FiraSans-Regular.otf",
)
UI_BOLD_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/opentype/fira/FiraSans-Medium.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)

THEMES: dict[str, dict[str, tuple[int, int, int]]] = {
    "dark": {
        "bg": (18, 22, 31),
        "gutter_bg": (24, 30, 42),
        "gutter_fg": (106, 120, 150),
        "toolbar_bg": (27, 34, 48),
        "toolbar_border": (48, 60, 84),
        "btn_bg": (39, 49, 69),
        "btn_hover": (55, 69, 96),
        "btn_fg": (230, 235, 245),
        "text_fg": (238, 242, 250),
        "caret": (238, 184, 92),
        "sel_word_bg": (44, 68, 108),
        "sel_word_border": (98, 168, 242),
        "sel_char_bg": (66, 56, 36),
        "sel_char_border": (238, 184, 92),
        "pick_bg": (34, 82, 74),
        "pick_border": (82, 214, 178),
        "sec_bg": (76, 54, 98),
        "sec_border": (192, 138, 248),
        "inv_bg": (246, 239, 224),
        "inv_fg": (17, 21, 30),
        "inv_border": (235, 180, 90),
        "hud_bg": (22, 28, 40),
        "hud_card": (31, 39, 56),
        "hud_card_hover": (40, 50, 72),
        "hud_muted": (118, 132, 160),
        "accent_fluent": (228, 162, 62),
        "accent_preview": (72, 188, 212),
        "accent_on": (64, 182, 126),
        "accent_rec": (224, 72, 78),
        "accent_gold": (234, 179, 68),
        "modal_bg": (24, 31, 45),
        "modal_section": (32, 41, 59),
        "status_bg": (14, 18, 26),
        "status_fg": (198, 208, 228),
    },
    "parchment": {
        "bg": (246, 241, 229),
        "gutter_bg": (235, 228, 211),
        "gutter_fg": (126, 114, 92),
        "toolbar_bg": (226, 217, 196),
        "toolbar_border": (192, 180, 154),
        "btn_bg": (212, 201, 176),
        "btn_hover": (196, 184, 156),
        "btn_fg": (34, 30, 24),
        "text_fg": (26, 23, 18),
        "caret": (168, 74, 36),
        "sel_word_bg": (214, 226, 242),
        "sel_word_border": (54, 108, 172),
        "sel_char_bg": (238, 222, 186),
        "sel_char_border": (168, 94, 32),
        "pick_bg": (204, 232, 218),
        "pick_border": (38, 134, 96),
        "sec_bg": (226, 212, 238),
        "sec_border": (124, 74, 168),
        "inv_bg": (28, 34, 48),
        "inv_fg": (250, 246, 236),
        "inv_border": (168, 74, 36),
        "hud_bg": (237, 230, 214),
        "hud_card": (226, 218, 199),
        "hud_card_hover": (216, 206, 184),
        "hud_muted": (124, 112, 92),
        "accent_fluent": (188, 106, 28),
        "accent_preview": (36, 122, 152),
        "accent_on": (44, 136, 86),
        "accent_rec": (198, 54, 58),
        "accent_gold": (184, 126, 24),
        "modal_bg": (244, 238, 224),
        "modal_section": (233, 225, 207),
        "status_bg": (218, 208, 186),
        "status_fg": (46, 40, 32),
    },
}

TOOLBAR_H = 84
STATUS_H = 30
GUTTER_W = 54
RIGHT_PANEL_W = 436


def _pick_font_path(candidates: tuple[str, ...]) -> str | None:
    for p in candidates:
        if Path(p).exists():
            return p
    return None


def wrap_text_lines(font: pygame.font.Font, text: str, max_w: int) -> list[str]:
    """Word-wrap UTF-8 text cleanly within `max_w` pixels."""
    if not text:
        return []
    max_w = max(80, max_w)
    out: list[str] = []
    for para in text.splitlines():
        words = para.split(" ")
        if not words:
            out.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            cand = f"{cur} {w}"
            if font.size(cand)[0] <= max_w:
                cur = cand
            else:
                out.append(cur)
                cur = w
        out.append(cur)
    return out


@dataclass
class ClickZone:
    action_id: str
    rect: pygame.Rect
    payload: str = ""


class EditorUI:
    def __init__(self, validator: MatrixValidator) -> None:
        self.validator = validator
        self.theme_name: str = "dark"
        self.font_size: int = 25
        self.show_right_panel: bool = True
        self.right_tab: str = "feed"  # "feed" | "hud"
        self.greek_mode: bool = True

        # Feed & fuzzy search state
        self.search_query: str = ""
        self.search_focused: bool = False
        self.feed_scroll_px: int = 0
        self.feed_max_scroll_px: int = 0

        # Detail modal state
        self.modal_entry_id: str | None = None
        self.modal_scroll_px: int = 0
        self.modal_max_scroll_px: int = 0

        self.last_raw_key_desc: str = "None"
        self.flash_msg: str = ""
        self.flash_until_ms: int = 0
        self.reference_base: str = "α"

        self._mono_path = _pick_font_path(MONO_FONT_CANDIDATES)
        self._ui_path = _pick_font_path(UI_FONT_CANDIDATES)
        self._ui_bold_path = _pick_font_path(UI_BOLD_CANDIDATES)
        self._rebuild_fonts()

        self.toolbar_zones: list[ClickZone] = []
        self.panel_zones: list[ClickZone] = []
        self.modal_zones: list[ClickZone] = []
        self.modal_box_rect: pygame.Rect | None = None

    def _load_font(self, path: str | None, size: int, fallback: str) -> pygame.font.Font:
        if path is not None:
            return pygame.font.Font(path, size)
        return pygame.font.SysFont(fallback, size)

    def _rebuild_fonts(self) -> None:
        self.editor_font = self._load_font(self._mono_path, self.font_size, "monospace")
        self.hud_glyph_font = self._load_font(self._mono_path, 21, "monospace")
        self.modal_head_font = self._load_font(self._ui_bold_path, 22, "sans")
        self.ui_bold = self._load_font(self._ui_bold_path, 14, "sans")
        self.ui_font = self._load_font(self._ui_path, 14, "sans")
        self.ui_small = self._load_font(self._ui_path, 12, "sans")
        self.line_h = max(int(self.font_size * 1.48), self.editor_font.get_linesize() + 6)
        self.char_w = max(10, self.editor_font.size("α")[0])

    def adjust_font_size(self, delta: int) -> None:
        new_sz = max(16, min(44, self.font_size + delta))
        if new_sz != self.font_size:
            self.font_size = new_sz
            self._rebuild_fonts()

    def toggle_theme(self) -> None:
        self.theme_name = "parchment" if self.theme_name == "dark" else "dark"

    def set_flash(self, msg: str, duration_ms: int = 2600) -> None:
        self.flash_msg = msg
        self.flash_until_ms = pygame.time.get_ticks() + duration_ms

    def open_modal(self, entry_id: str) -> None:
        self.modal_entry_id = entry_id
        self.modal_scroll_px = 0

    def close_modal(self) -> None:
        self.modal_entry_id = None
        self.modal_scroll_px = 0

    def editor_width(self, win_w: int) -> int:
        if self.show_right_panel and win_w >= 860:
            return win_w - RIGHT_PANEL_W
        return win_w

    def visible_editor_rows(self, win_h: int) -> int:
        usable = max(self.line_h, win_h - TOOLBAR_H - STATUS_H - 16)
        return max(1, usable // self.line_h)

    def hit_test_modal(self, pos: tuple[int, int]) -> ClickZone | None:
        if self.modal_entry_id is None:
            return None
        for z in self.modal_zones:
            if z.rect.collidepoint(pos):
                return z
        if self.modal_box_rect is not None and not self.modal_box_rect.collidepoint(pos):
            return ClickZone("modal_close", pygame.Rect(0, 0, 1, 1))
        return ClickZone("modal_noop", pygame.Rect(0, 0, 1, 1))

    def hit_test_toolbar(self, pos: tuple[int, int]) -> ClickZone | None:
        for z in self.toolbar_zones:
            if z.rect.collidepoint(pos):
                return z
        return None

    def hit_test_right_panel(self, pos: tuple[int, int]) -> ClickZone | None:
        for z in self.panel_zones:
            if z.rect.collidepoint(pos):
                return z
        return None

    def pixel_to_caret(self, pos: tuple[int, int], buf: TextBuffer, win_w: int, win_h: int) -> tuple[int, int] | None:
        x, y = pos
        ed_right = self.editor_width(win_w)
        if y < TOOLBAR_H or y >= win_h - STATUS_H:
            return None
        if x < GUTTER_W or x >= ed_right:
            return None
        clicked_row = buf.scroll_row + (y - TOOLBAR_H - 8) // self.line_h
        clicked_row = max(0, min(len(buf.lines) - 1, clicked_row))
        line = buf.lines[clicked_row]
        rel_x = x - (GUTTER_W + 12)
        if rel_x <= 0 or not line:
            return (clicked_row, 0)
        best_col = len(line)
        for idx in range(len(line) + 1):
            w = self.editor_font.size(line[:idx])[0]
            if w >= rel_x:
                prev_w = self.editor_font.size(line[: idx - 1])[0] if idx > 0 else 0
                best_col = idx - 1 if (rel_x - prev_w) < (w - rel_x) else idx
                break
        return (clicked_row, best_col)

    def render(
        self,
        surf: pygame.Surface,
        buf: TextBuffer,
        sm: OttentosStateMachine,
        store: StudyStore,
        numlock_on: bool,
        mouse_pos: tuple[int, int],
    ) -> None:
        t = THEMES[self.theme_name]
        win_w, win_h = surf.get_size()
        surf.fill(t["bg"])

        if sm.active is not None:
            self.reference_base = sm.active.base

        self._draw_toolbar(surf, t, buf, sm, store, numlock_on, mouse_pos, win_w)
        ed_w = self.editor_width(win_w)
        self._draw_editor(surf, t, buf, sm, ed_w, win_w, win_h, mouse_pos)
        if ed_w < win_w:
            self._draw_right_panel(surf, t, sm, store, ed_w, win_w - ed_w, win_h, mouse_pos)
        else:
            self.panel_zones = []
        self._draw_status(surf, t, buf, sm, win_w, win_h)

        if self.modal_entry_id is not None:
            ent = store.get_entry(self.modal_entry_id)
            if ent is None:
                self.modal_entry_id = None
            else:
                self._draw_modal(surf, t, ent, mouse_pos, win_w, win_h)
        else:
            self.modal_zones = []
            self.modal_box_rect = None

    # ── Top 2-Row Toolbar ─────────────────────────────────────────────────────

    def _draw_toolbar(
        self,
        surf: pygame.Surface,
        t: dict[str, tuple[int, int, int]],
        buf: TextBuffer,
        sm: OttentosStateMachine,
        store: StudyStore,
        numlock_on: bool,
        mouse_pos: tuple[int, int],
        win_w: int,
    ) -> None:
        pygame.draw.rect(surf, t["toolbar_bg"], (0, 0, win_w, TOOLBAR_H))
        pygame.draw.line(surf, t["toolbar_border"], (0, 41), (win_w, 41), 1)
        pygame.draw.line(surf, t["toolbar_border"], (0, TOOLBAR_H - 1), (win_w, TOOLBAR_H - 1), 1)
        self.toolbar_zones = []

        sec_active = buf.copy_mode == "section"
        ser_active = buf.copy_mode == "series"
        pick_lbl = f"Pick Words ({len(buf.picked_words)}) ↵" if ser_active else "Pick Words ↵"
        sec_lbl = "Section: Click END" if (sec_active and buf.section_start) else ("Section: Click START" if sec_active else "Copy Section")

        row1: list[tuple[str, str, tuple[int, int, int] | None]] = [
            ("new", "New", None),
            ("save", "Save", None),
            ("copy_all", "Copy All", None),
            ("copy_section", sec_lbl, t["sec_border"] if sec_active else None),
            ("copy_series", pick_lbl, t["pick_border"] if ser_active else None),
            (
                "toggle_nav",
                f"Cursor: {'WORD' if buf.nav_mode == 'word' else 'CHAR'} (F2)",
                t["accent_preview"] if buf.nav_mode == "word" else t["accent_fluent"],
            ),
            (
                "toggle_compose",
                "COMPOSE: ON" if sm.compose_armed else "COMPOSE: OFF",
                t["accent_on"] if sm.compose_armed else None,
            ),
            (
                "numlock_info",
                "NUMLK: FLUENT" if numlock_on else "NUMLK: PREVIEW",
                t["accent_fluent"] if numlock_on else t["accent_preview"],
            ),
            (
                "toggle_lang",
                f"gr+simple · {'Smart ς' if sm.smart_sigma else 'Raw σ'}" if self.greek_mode else "ENG (ASCII)",
                t["accent_on"] if self.greek_mode else None,
            ),
            ("font_dec", "A-", None),
            ("font_inc", f"A+({self.font_size})", None),
            ("toggle_theme", "Theme", None),
        ]

        ukind, utext, _ = buf.selected_unit()
        if sm.active is not None:
            sel_disp = f"Composing: «{sm.current_glyph()}»"
        elif utext:
            clipped = utext if len(utext) <= 16 else utext[:15] + "…"
            sel_disp = f"Selected {ukind.upper()}: «{clipped}»"
        else:
            sel_disp = f"Selected {ukind.upper()}: —"

        rec_on = store.recorder.is_recording
        row2: list[tuple[str, str, tuple[int, int, int] | None]] = [
            ("sel_info", sel_disp, None),
            ("speak_ttl", "▶ Narrate TTL (F7)", t["accent_preview"] if utext or sm.active else None),
            ("save_eleven", "★ ElevenLabs + Lex (F8)", t["accent_gold"] if utext or sm.active else None),
            (
                "toggle_mic",
                "■ Stop Mic (F6)" if rec_on else "● Rec Mic -> Greek (F6)",
                t["accent_rec"] if rec_on else None,
            ),
            (
                "toggle_autottl",
                "Auto-TTL: ON" if store.auto_play_ttl_on_word else "Auto-TTL: OFF",
                t["accent_on"] if store.auto_play_ttl_on_word else None,
            ),
            (
                "tab_feed",
                f"Feed ({len(store.entries)})",
                t["accent_on"] if (self.show_right_panel and self.right_tab == "feed") else None,
            ),
            (
                "tab_hud",
                "3×3 Lattice (F3)",
                t["accent_on"] if (self.show_right_panel and self.right_tab == "hud") else None,
            ),
        ]

        for row_idx, specs in ((0, row1), (1, row2)):
            x = 8
            y = 6 if row_idx == 0 else 47
            h = 30
            for action_id, label, badge in specs:
                tw, th = self.ui_font.size(label)
                bw = tw + 16
                if x + bw > win_w - 6:
                    break
                rect = pygame.Rect(x, y, bw, h)
                hovered = self.modal_entry_id is None and rect.collidepoint(mouse_pos)
                fill = badge if badge is not None else (t["btn_hover"] if hovered else t["btn_bg"])
                fg = (16, 20, 28) if badge is not None else t["btn_fg"]
                pygame.draw.rect(surf, fill, rect, border_radius=5)
                surf.blit(self.ui_font.render(label, True, fg), (rect.x + 8, rect.y + (h - th) // 2))
                self.toolbar_zones.append(ClickZone(action_id, rect))
                x += bw + 5

    # ── Main Text Editor Canvas (Selection + Copy Highlights + Compose Cell) ──

    def _col_x(self, line_str: str, col: int, text_x0: int) -> int:
        col = max(0, min(len(line_str), col))
        return text_x0 + self.editor_font.size(line_str[:col])[0]

    def _draw_span_box(
        self,
        surf: pygame.Surface,
        line_str: str,
        start_col: int,
        end_col: int,
        text_x0: int,
        y: int,
        fill: tuple[int, int, int],
        border: tuple[int, int, int],
        badge_txt: str = "",
    ) -> None:
        x1 = self._col_x(line_str, start_col, text_x0)
        x2 = max(x1 + 10, self._col_x(line_str, end_col, text_x0))
        r = pygame.Rect(x1 - 2, y + 1, x2 - x1 + 4, self.line_h - 4)
        pygame.draw.rect(surf, fill, r, border_radius=4)
        pygame.draw.rect(surf, border, r, width=2, border_radius=4)
        if badge_txt:
            bs = self.ui_small.render(badge_txt, True, (14, 18, 24))
            br = pygame.Rect(r.right - bs.get_width() - 4, r.y - 2, bs.get_width() + 6, bs.get_height() + 2)
            pygame.draw.rect(surf, border, br, border_radius=3)
            surf.blit(bs, (br.x + 3, br.y + 1))

    def _draw_editor(
        self,
        surf: pygame.Surface,
        t: dict[str, tuple[int, int, int]],
        buf: TextBuffer,
        sm: OttentosStateMachine,
        ed_w: int,
        win_w: int,
        win_h: int,
        mouse_pos: tuple[int, int],
    ) -> None:
        body_y = TOOLBAR_H
        body_h = win_h - TOOLBAR_H - STATUS_H
        pygame.draw.rect(surf, t["gutter_bg"], (0, body_y, GUTTER_W, body_h))
        pygame.draw.line(surf, t["toolbar_border"], (GUTTER_W, body_y), (GUTTER_W, body_y + body_h), 1)

        vis_rows = self.visible_editor_rows(win_h)
        buf.ensure_caret_visible(vis_rows)

        # Compute whole-word hover preview when in Pick Words / Copy Section / WORD mode
        hovered_word: WordSpan | None = None
        if self.modal_entry_id is None and (buf.copy_mode in ("section", "series") or buf.nav_mode == "word"):
            hov_rc = self.pixel_to_caret(mouse_pos, buf, win_w, win_h)
            if hov_rc is not None:
                hovered_word = buf.word_at(hov_rc[0], hov_rc[1], snap_nearest=True)

        clip_prev = surf.get_clip()
        surf.set_clip(pygame.Rect(0, body_y, ed_w, body_h))

        text_x0 = GUTTER_W + 12
        active_pill_anchor: tuple[int, int] | None = None
        ukind, _, uspan = buf.selected_unit()

        # Map picked words by row for fast badge rendering
        picked_by_row: dict[int, list[tuple[int, WordSpan]]] = {}
        for idx_p, pw in enumerate(buf.picked_words, 1):
            picked_by_row.setdefault(pw.row, []).append((idx_p, pw))

        for idx in range(vis_rows + 1):
            line_idx = buf.scroll_row + idx
            if line_idx >= len(buf.lines):
                break
            y = body_y + 8 + idx * self.line_h
            line_str = buf.lines[line_idx]

            # Gutter line number
            ln_surf = self.ui_small.render(str(line_idx + 1), True, t["gutter_fg"])
            surf.blit(ln_surf, (GUTTER_W - ln_surf.get_width() - 10, y + (self.line_h - ln_surf.get_height()) // 2))

            # 0. Mouse-hover whole-word outline in Pick Words / Copy Section / WORD mode
            if hovered_word is not None and hovered_word.row == line_idx:
                hov_border = (
                    t["pick_border"]
                    if buf.copy_mode == "series"
                    else (t["sec_border"] if buf.copy_mode == "section" else t["sel_word_border"])
                )
                hx1 = self._col_x(line_str, hovered_word.start_col, text_x0)
                hx2 = max(hx1 + 10, self._col_x(line_str, hovered_word.end_col, text_x0))
                pygame.draw.rect(surf, hov_border, pygame.Rect(hx1 - 2, y + 1, hx2 - hx1 + 4, self.line_h - 4), width=1, border_radius=4)

            # 1. Section Start highlight
            if buf.section_start is not None and buf.section_start.row == line_idx:
                self._draw_span_box(
                    surf,
                    line_str,
                    buf.section_start.start_col,
                    buf.section_start.end_col,
                    text_x0,
                    y,
                    t["sec_bg"],
                    t["sec_border"],
                    "START",
                )

            # 2. Active Cursor Selection highlight (Word or Character) when not mid-compose
            if sm.active is None and line_idx == buf.row and uspan is not None:
                if ukind == "word" and isinstance(uspan, WordSpan):
                    self._draw_span_box(
                        surf, line_str, uspan.start_col, uspan.end_col, text_x0, y, t["sel_word_bg"], t["sel_word_border"]
                    )
                elif ukind == "char" and isinstance(uspan, tuple):
                    _, c_start, c_end = uspan
                    self._draw_span_box(
                        surf, line_str, c_start, c_end, text_x0, y, t["sel_char_bg"], t["sel_char_border"]
                    )

            # 3. Picked Word Series highlights with [1], [2], [3] badges (always Emerald/Teal so picked state is unmistakable!)
            for ord_num, pw in picked_by_row.get(line_idx, ()):
                self._draw_span_box(
                    surf,
                    line_str,
                    pw.start_col,
                    pw.end_col,
                    text_x0,
                    y,
                    t["pick_bg"],
                    t["pick_border"],
                    str(ord_num),
                )

            # 4. Render line glyphs & active compose cell
            if line_idx != buf.row or sm.active is None:
                if line_str:
                    surf.blit(self.editor_font.render(line_str, True, t["text_fg"]), (text_x0, y))
                # Show thin character-insertion bar ONLY in CHAR mode when not in a word-copy workflow
                if line_idx == buf.row and sm.active is None and buf.nav_mode == "char" and buf.copy_mode is None:
                    caret_x = self._col_x(line_str, buf.col, text_x0)
                    if (pygame.time.get_ticks() // 530) % 2 == 0 or self.modal_entry_id is not None:
                        pygame.draw.rect(surf, t["caret"], (caret_x, y + 2, 2, self.line_h - 6))
                continue

            # Current row WITH active vowel composition cell
            prefix = line_str[: buf.col]
            suffix = line_str[buf.col :]
            cur_x = text_x0
            if prefix:
                ps = self.editor_font.render(prefix, True, t["text_fg"])
                surf.blit(ps, (cur_x, y))
                cur_x += ps.get_width()

            glyph = sm.current_glyph()
            gs = self.editor_font.render(glyph, True, t["inv_fg"])
            cell_w = max(self.char_w + 10, gs.get_width() + 10)
            cell_rect = pygame.Rect(cur_x, y - 1, cell_w, self.line_h - 2)
            pygame.draw.rect(surf, t["inv_bg"], cell_rect, border_radius=4)
            pygame.draw.rect(surf, t["inv_border"], cell_rect, width=2, border_radius=4)
            surf.blit(gs, (cur_x + (cell_w - gs.get_width()) // 2, y))
            active_pill_anchor = (cur_x, y + self.line_h + 2)
            cur_x += cell_w + 2

            if suffix:
                surf.blit(self.editor_font.render(suffix, True, t["text_fg"]), (cur_x, y))

        if sm.active is not None and sm.preview_mode and active_pill_anchor is not None:
            ring = sm.current_preview_ring()
            if ring:
                cur_rec = sm.current_record()
                parts = [f"[{r.glyph}]" if r == cur_rec else r.glyph for r in ring[:10]]
                ring_txt = "< " + " · ".join(parts) + (" … >" if len(ring) > 10 else " >")
                rs = self.hud_glyph_font.render(ring_txt, True, t["btn_fg"])
                px = min(max(text_x0, active_pill_anchor[0]), max(text_x0, ed_w - rs.get_width() - 24))
                py = min(active_pill_anchor[1], body_y + body_h - rs.get_height() - 12)
                pill = pygame.Rect(px, py, rs.get_width() + 16, rs.get_height() + 8)
                pygame.draw.rect(surf, t["toolbar_bg"], pill, border_radius=6)
                pygame.draw.rect(surf, t["accent_preview"], pill, width=1, border_radius=6)
                surf.blit(rs, (pill.x + 8, pill.y + 4))

        surf.set_clip(clip_prev)

    # ── Right Panel: Study Feed (Fuzzy Search + Newest-First Scroll) & 3x3 HUD ─

    def _draw_right_panel(
        self,
        surf: pygame.Surface,
        t: dict[str, tuple[int, int, int]],
        sm: OttentosStateMachine,
        store: StudyStore,
        x0: int,
        w: int,
        win_h: int,
        mouse_pos: tuple[int, int],
    ) -> None:
        body_y = TOOLBAR_H
        body_h = win_h - TOOLBAR_H - STATUS_H
        pygame.draw.rect(surf, t["hud_bg"], (x0, body_y, w, body_h))
        pygame.draw.line(surf, t["toolbar_border"], (x0, body_y), (x0, body_y + body_h), 1)
        self.panel_zones = []

        # Panel Tab Bar
        tab_h = 34
        half_w = (w - 24) // 2
        r_feed = pygame.Rect(x0 + 8, body_y + 6, half_w, tab_h - 6)
        r_hud = pygame.Rect(x0 + 16 + half_w, body_y + 6, half_w, tab_h - 6)
        for tid, rect, lbl in (
            ("tab_feed", r_feed, f"Study Feed · Newest ↓ ({len(store.entries)})"),
            ("tab_hud", r_hud, f"3×3 Lattice ({sm.active.base if sm.active else self.reference_base})"),
        ):
            active = (tid == "tab_feed" and self.right_tab == "feed") or (tid == "tab_hud" and self.right_tab == "hud")
            pygame.draw.rect(surf, t["accent_on"] if active else t["btn_bg"], rect, border_radius=5)
            fg = (16, 20, 28) if active else t["btn_fg"]
            ls = self.ui_small.render(lbl, True, fg)
            surf.blit(ls, (rect.x + (rect.width - ls.get_width()) // 2, rect.y + (rect.height - ls.get_height()) // 2))
            self.panel_zones.append(ClickZone(tid, rect))

        if self.right_tab == "hud":
            self._draw_3x3_lattice(surf, t, sm, x0, body_y + tab_h + 6, w, body_h - tab_h - 6)
            return

        # ── Study Feed Tab: Fuzzy Search Bar + Vertical Scroll List ──
        sy = body_y + tab_h + 8
        srect = pygame.Rect(x0 + 10, sy, w - 52, 32)
        crect = pygame.Rect(x0 + w - 38, sy, 28, 32)
        pygame.draw.rect(surf, t["bg"], srect, border_radius=5)
        pygame.draw.rect(
            surf, t["accent_preview"] if self.search_focused else t["toolbar_border"], srect, width=2 if self.search_focused else 1, border_radius=5
        )
        if self.search_query:
            q_disp = f"Search: {self.search_query}" + ("|" if self.search_focused else "")
            q_fg = t["text_fg"]
        else:
            q_disp = "Fuzzy search Greek / sound / grammar…" + ("|" if self.search_focused else "")
            q_fg = t["hud_muted"]
        surf.blit(self.ui_font.render(q_disp, True, q_fg), (srect.x + 8, srect.y + 7))
        self.panel_zones.append(ClickZone("focus_search", srect))

        pygame.draw.rect(surf, t["btn_bg"], crect, border_radius=5)
        xs = self.ui_font.render("✕", True, t["btn_fg"])
        surf.blit(xs, (crect.x + (crect.width - xs.get_width()) // 2, crect.y + 7))
        self.panel_zones.append(ClickZone("clear_search", crect))

        list_y = sy + 40
        list_h = body_y + body_h - list_y - 4
        list_clip = pygame.Rect(x0, list_y, w, list_h)

        filtered = store.search(self.search_query)
        card_h = 78
        card_gap = 6
        total_h = max(0, len(filtered) * (card_h + card_gap))
        self.feed_max_scroll_px = max(0, total_h - list_h + 12)
        self.feed_scroll_px = max(0, min(self.feed_scroll_px, self.feed_max_scroll_px))

        prev_clip = surf.get_clip()
        surf.set_clip(list_clip)

        badge_map = {
            "accent": ("ACCENT · 11Labs", t["accent_fluent"]),
            "lex_eleven": ("★ LEX · 11Labs", t["accent_gold"]),
            "word_ttl": ("WORD · TTL", t["accent_preview"]),
            "char_ttl": ("CHAR · TTL", t["accent_preview"]),
            "mic_lookup": ("MIC · STT", t["accent_rec"]),
        }

        for i, ent in enumerate(filtered):
            cy = list_y + i * (card_h + card_gap) - self.feed_scroll_px
            if cy + card_h < list_y or cy > list_y + list_h:
                continue
            crect_item = pygame.Rect(x0 + 10, cy, w - 24, card_h)
            hovered = self.modal_entry_id is None and list_clip.collidepoint(mouse_pos) and crect_item.collidepoint(mouse_pos)
            pygame.draw.rect(surf, t["hud_card_hover"] if hovered else t["hud_card"], crect_item, border_radius=7)
            pygame.draw.rect(surf, t["toolbar_border"], crect_item, width=1, border_radius=7)

            b_txt, b_col = badge_map.get(ent.kind, ("ENTRY", t["accent_on"]))
            if ent.status == "pending":
                b_txt = "WORKING…"
            bs = self.ui_small.render(b_txt, True, (16, 20, 28))
            brect = pygame.Rect(crect_item.x + 8, crect_item.y + 7, bs.get_width() + 10, 18)
            pygame.draw.rect(surf, b_col, brect, border_radius=4)
            surf.blit(bs, (brect.x + 5, brect.y + 2))

            # Quick Play audio button on right of card
            has_audio = bool(ent.eleven_wav or ent.ttl_wav or ent.mic_wav)
            play_rect = pygame.Rect(crect_item.right - 56, crect_item.y + 7, 48, 22)
            pygame.draw.rect(surf, t["accent_on"] if has_audio else t["btn_bg"], play_rect, border_radius=4)
            ps = self.ui_small.render("▶ Play", True, (16, 20, 28) if has_audio else t["hud_muted"])
            surf.blit(ps, (play_rect.x + (play_rect.width - ps.get_width()) // 2, play_rect.y + 3))

            # Title & subtitle
            max_title_w = crect_item.width - 20
            title_str = ent.title
            while len(title_str) > 8 and self.ui_bold.size(title_str)[0] > max_title_w:
                title_str = title_str[:-2] + "…"
            surf.blit(self.ui_bold.render(title_str, True, t["text_fg"]), (crect_item.x + 8, crect_item.y + 30))

            sub_str = ent.subtitle or ent.greek_sentence or ""
            while len(sub_str) > 8 and self.ui_small.size(sub_str)[0] > max_title_w:
                sub_str = sub_str[:-2] + "…"
            surf.blit(self.ui_small.render(sub_str, True, t["gutter_fg"]), (crect_item.x + 8, crect_item.y + 52))

            # Visible clickable zones (clipped to list viewport)
            vis_play = play_rect.clip(list_clip)
            if vis_play.height > 0:
                self.panel_zones.append(ClickZone("card_play", vis_play, ent.id))
            vis_card = crect_item.clip(list_clip)
            if vis_card.height > 0:
                self.panel_zones.append(ClickZone("card_open", vis_card, ent.id))

        # Subtle scrollbar
        if self.feed_max_scroll_px > 0 and total_h > 0:
            sb_h = max(28, int(list_h * list_h / total_h))
            sb_y = list_y + int((list_h - sb_h) * (self.feed_scroll_px / self.feed_max_scroll_px))
            pygame.draw.rect(surf, t["toolbar_border"], (x0 + w - 8, sb_y, 4, sb_h), border_radius=2)

        surf.set_clip(prev_clip)

    def _draw_3x3_lattice(
        self,
        surf: pygame.Surface,
        t: dict[str, tuple[int, int, int]],
        sm: OttentosStateMachine,
        x0: int,
        y0: int,
        w: int,
        h: int,
    ) -> None:
        base = sm.active.base if sm.active is not None else self.reference_base
        pos = sm.active.word_position if sm.active is not None else "initial"
        cur_rec = sm.current_record()
        iota_on = bool(cur_rec.iota_sub) if cur_rec is not None else False

        pad = x0 + 16
        y = y0 + 6
        hdr = f"ACTIVE NUCLEUS: {base} ({pos})" if sm.active else f"REFERENCE LATTICE: {base} (idle)"
        surf.blit(self.ui_bold.render(hdr, True, t["btn_fg"]), (pad, y))
        y += 22

        if sm.active is not None:
            layers_desc = ", ".join(f"{a}={v}" for a, v in sm.active.committed_layers) or "none"
            w_desc = f"{sm.active.working_layer[0]}={sm.active.working_layer[1]}" if sm.active.working_layer else "none"
            surf.blit(self.ui_small.render(f"Stack: [{layers_desc}]  Working: {w_desc}", True, t["gutter_fg"]), (pad, y))
        else:
            surf.blit(self.ui_small.render("Type any Greek vowel (α ε η ι ο υ ω ρ) to compose", True, t["gutter_fg"]), (pad, y))
        y += 24

        surf.blit(self.ui_small.render("3×3 ONSET × CADENCE (— = strict no-op)", True, t["accent_fluent"]), (pad, y))
        y += 20

        col_headers = [("Sm (/)", "smooth"), ("Ro (*)", "rough"), ("Dia (5)", "diaeresis")]
        row_headers = [("Grv (4)", "grave"), ("Cir (8)", "circumflex"), ("Acu (6)", "acute")]
        grid = self.validator.grid_3x3(base, iota_sub=iota_on, word_position=pos)

        label_w = 68
        cell_w = 96
        cell_h = 40
        for ci, (chdr, _) in enumerate(col_headers):
            cs = self.ui_small.render(chdr, True, t["gutter_fg"])
            surf.blit(cs, (pad + label_w + ci * (cell_w + 8) + (cell_w - cs.get_width()) // 2, y))
        y += 20

        for rlabel, cad in row_headers:
            rs = self.ui_small.render(rlabel, True, t["gutter_fg"])
            surf.blit(rs, (pad, y + (cell_h - rs.get_height()) // 2))
            for ci, (_, ons) in enumerate(col_headers):
                cx = pad + label_w + ci * (cell_w + 8)
                rect = pygame.Rect(cx, y, cell_w, cell_h)
                rec = grid.get((cad, ons))
                is_selected = cur_rec is not None and rec is not None and cur_rec.glyph == rec.glyph
                if is_selected:
                    pygame.draw.rect(surf, t["inv_bg"], rect, border_radius=6)
                    pygame.draw.rect(surf, t["inv_border"], rect, width=2, border_radius=6)
                    gs = self.hud_glyph_font.render(rec.glyph, True, t["inv_fg"])
                elif rec is not None:
                    pygame.draw.rect(surf, t["hud_card"], rect, border_radius=6)
                    gs = self.hud_glyph_font.render(rec.glyph, True, t["text_fg"])
                else:
                    pygame.draw.rect(surf, t["hud_bg"], rect, border_radius=6)
                    pygame.draw.rect(surf, t["toolbar_border"], rect, width=1, border_radius=6)
                    gs = self.ui_font.render("—", True, t["hud_muted"])
                surf.blit(gs, (rect.x + (cell_w - gs.get_width()) // 2, rect.y + (cell_h - gs.get_height()) // 2))
            y += cell_h + 6

        y += 8
        s1 = self.validator.series1_medial(base, iota_sub=iota_on, word_position=pos)
        s2 = self.validator.series2_onset(base, iota_sub=iota_on, word_position=pos)
        s1_str = "   ".join(f"{lbl}: {s1[k].glyph if s1[k] else '—'}" for lbl, k in (("4", "grave"), ("8", "circumflex"), ("6", "acute")))
        s2_str = "   ".join(f"{lbl}: {s2[k].glyph if s2[k] else '—'}" for lbl, k in (("/", "smooth"), ("*", "rough"), ("5", "diaeresis")))
        surf.blit(self.ui_small.render("Series 1 (Medial Cadence):", True, t["gutter_fg"]), (pad, y))
        y += 18
        surf.blit(self.hud_glyph_font.render(s1_str, True, t["text_fg"]), (pad, y))
        y += 28

        surf.blit(self.ui_small.render("Series 2 (Onset Only):", True, t["gutter_fg"]), (pad, y))
        y += 18
        surf.blit(self.hud_glyph_font.render(s2_str, True, t["text_fg"]), (pad, y))
        y += 28

        sub_rec = self.validator.resolve(base, cur_rec.onset if cur_rec else "none", cur_rec.cadence if cur_rec else "none", True, pos)
        if iota_on and cur_rec is not None:
            sub_txt = f"KP_2 Iota Subscript: {cur_rec.glyph} [ACTIVE]"
        elif sub_rec is not None:
            sub_txt = f"KP_2 Iota Subscript: -> {sub_rec.glyph}"
        else:
            sub_txt = "KP_2 Iota Subscript: — (no-op)"
        surf.blit(self.ui_font.render(sub_txt, True, t["btn_fg"] if sub_rec else t["hud_muted"]), (pad, y))

    # ── Detail Modal (Audio Playback + Ancient/Koine Grammar + MorphGNT + Logeion) ─

    def _draw_modal(
        self,
        surf: pygame.Surface,
        t: dict[str, tuple[int, int, int]],
        ent: StudyEntry,
        mouse_pos: tuple[int, int],
        win_w: int,
        win_h: int,
    ) -> None:
        self.modal_zones = []
        # Translucent dark backdrop
        overlay = pygame.Surface((win_w, win_h), pygame.SRCALPHA)
        overlay.fill((8, 11, 18, 190))
        surf.blit(overlay, (0, 0))

        mw = min(980, win_w - 64)
        mh = min(680, win_h - 60)
        mx = (win_w - mw) // 2
        my = (win_h - mh) // 2
        mrect = pygame.Rect(mx, my, mw, mh)
        self.modal_box_rect = mrect

        pygame.draw.rect(surf, t["modal_bg"], mrect, border_radius=10)
        pygame.draw.rect(surf, t["accent_preview"], mrect, width=2, border_radius=10)

        # Header
        surf.blit(self.modal_head_font.render(ent.title[:68], True, t["text_fg"]), (mx + 20, my + 14))
        close_r = pygame.Rect(mx + mw - 86, my + 12, 70, 30)
        pygame.draw.rect(surf, t["btn_bg"], close_r, border_radius=6)
        cs = self.ui_bold.render("✕ Esc", True, t["btn_fg"])
        surf.blit(cs, (close_r.x + (close_r.width - cs.get_width()) // 2, close_r.y + 7))
        self.modal_zones.append(ClickZone("modal_close", close_r))

        # Audio & Action Button Row
        by = my + 52
        bx = mx + 20
        has_el = ent.resolve_audio_path("eleven_wav") is not None
        has_ttl = ent.resolve_audio_path("ttl_wav") is not None
        has_mic = ent.resolve_audio_path("mic_wav") is not None

        modal_btns: list[tuple[str, str, tuple[int, int, int] | None]] = [
            ("modal_play_eleven", "▶ ElevenLabs Audio" if has_el else "▶ Synth ElevenLabs", t["accent_gold"] if has_el else None),
            ("modal_play_ttl", "▶ TTL Audio (eSpeak)", t["accent_preview"] if has_ttl else None),
        ]
        if has_mic:
            modal_btns.append(("modal_play_mic", "▶ Mic Recording", t["accent_rec"]))
        modal_btns.extend(
            [
                ("modal_stop_audio", "■ Stop", None),
                ("modal_fetch_lex", "★ 11Labs + Logeion + MorphGNT", None),
                ("modal_copy_greek", "Copy Greek", None),
                ("modal_insert_greek", "↵ Insert", None),
            ]
        )

        for aid, lbl, badge in modal_btns:
            tw, th = self.ui_font.size(lbl)
            bw = tw + 18
            if bx + bw > mx + mw - 16:
                break
            r = pygame.Rect(bx, by, bw, 30)
            hov = r.collidepoint(mouse_pos)
            fill = badge if badge is not None else (t["btn_hover"] if hov else t["btn_bg"])
            fg = (16, 20, 28) if badge is not None else t["btn_fg"]
            pygame.draw.rect(surf, fill, r, border_radius=5)
            surf.blit(self.ui_font.render(lbl, True, fg), (r.x + 9, r.y + (30 - th) // 2))
            self.modal_zones.append(ClickZone(aid, r, ent.id))
            bx += bw + 7

        pygame.draw.line(surf, t["toolbar_border"], (mx + 16, by + 38), (mx + mw - 16, by + 38), 1)

        # Build structured sections for scrollable modal body
        sections: list[tuple[str, list[str]]] = []
        phon_lines: list[str] = [f"Greek Surface:  {ent.greek}"]
        if ent.syllables:
            phon_lines.append(f"Syllables:      {ent.syllables}")
        if ent.phonetic_english:
            phon_lines.append(f"Cue / Keypad:   {ent.phonetic_english}")
        if ent.sound_cue:
            phon_lines.append(f"Sound Contour:  {ent.sound_cue}")
        if ent.shape_association:
            phon_lines.append(f"Shape / Visual: {ent.shape_association}")
        if ent.transcript_raw:
            phon_lines.append(f"Mic Transcript: {ent.transcript_raw}")
        sections.append(("SOUND & PHONETIC BREAKDOWN", phon_lines))

        if ent.greek_sentence or ent.sentence_translation:
            s_lines = []
            if ent.greek_sentence:
                s_lines.append(ent.greek_sentence)
            if ent.sentence_translation:
                s_lines.append(f"— {ent.sentence_translation}")
            sections.append(("EXAMPLE GREEK SENTENCE", s_lines))

        if ent.grammar_ancient or ent.grammar_koine:
            g_lines = []
            if ent.grammar_ancient:
                g_lines.append(f"Ancient (Classical / Attic): {ent.grammar_ancient}")
            if ent.grammar_koine:
                g_lines.append(f"Koine (Hellenistic / NT):    {ent.grammar_koine}")
            sections.append(("GRAMMATICAL MEANING: ANCIENT ATTIC & KOINE GREEK", g_lines))

        if ent.llm_candidates:
            c_lines = [
                f"• {c.get('greek', '')}  [{c.get('diacritics_note', '')}] — {c.get('why_match', '')}"
                for c in ent.llm_candidates[:5]
            ]
            sections.append(("SPOKEN TRANSCRIPT -> POLYTONIC VARIATIONS (RTX 3060)", c_lines))

        if ent.morphgnt:
            m_lines: list[str] = []
            for ex in ent.morphgnt.get("matches", [])[:5]:
                m_lines.append(
                    f"Exact MorphGNT Lemma: {ex.get('lemma')} ({ex.get('pos')}) [{ex.get('citation')}] — \"{ex.get('gloss')}\""
                )
            for sp in ent.morphgnt.get("surface_parses", [])[:4]:
                m_lines.append(f"  ↳ SBLGNT Surface Parse: {sp.get('lemma')} · {sp.get('pos')} {sp.get('parse')} ({sp.get('sample_ref')})")
            for cl in ent.morphgnt.get("closest", [])[:5]:
                m_lines.append(f"Closest Lexeme: {cl.get('lemma')} ({cl.get('pos')}) — \"{cl.get('gloss')}\"")
            if m_lines:
                sections.append(("LOCAL FORKED MORPHGNT & CONCEPTUAL LEXICON", m_lines))

        if ent.logeion and (ent.logeion.get("shortdefs") or ent.logeion.get("dictionaries")):
            l_lines: list[str] = []
            if ent.logeion.get("lemma"):
                parses_str = ", ".join(f"{p.get('lemma')}:{p.get('parse')}" for p in ent.logeion.get("parses", [])[:4])
                l_lines.append(f"Headword: {ent.logeion['lemma']}" + (f"   (Parses: {parses_str})" if parses_str else ""))
            for sd in ent.logeion.get("shortdefs", [])[:5]:
                l_lines.append(f"• Shortdef: {sd}")
            for d in ent.logeion.get("dictionaries", [])[:6]:
                l_lines.append(f"[{d.get('dictionary', 'Lexicon')}] {d.get('text', '')[:520]}")
            sections.append(("UCHICAGO LOGEION LEXICA (LSJ · Abbott-Smith · Autenrieth · Middle Liddell)", l_lines))

        content_y0 = by + 46
        content_h = my + mh - content_y0 - 12
        content_rect = pygame.Rect(mx + 16, content_y0, mw - 32, content_h)
        text_max_w = content_rect.width - 32

        # Pre-wrap all section lines so we know exact total height
        rendered_blocks: list[tuple[str, list[str], int]] = []
        total_h = 0
        for sec_hdr, raw_lines in sections:
            wrapped: list[str] = []
            for rl in raw_lines:
                wrapped.extend(wrap_text_lines(self.ui_font, rl, text_max_w))
            bh = 28 + len(wrapped) * 20 + 12
            rendered_blocks.append((sec_hdr, wrapped, bh))
            total_h += bh + 8

        self.modal_max_scroll_px = max(0, total_h - content_h + 8)
        self.modal_scroll_px = max(0, min(self.modal_scroll_px, self.modal_max_scroll_px))

        prev_clip = surf.get_clip()
        surf.set_clip(content_rect)

        cy = content_y0 - self.modal_scroll_px
        for sec_hdr, wrapped, bh in rendered_blocks:
            if cy + bh >= content_y0 and cy <= content_y0 + content_h:
                box = pygame.Rect(content_rect.x + 4, cy, content_rect.width - 14, bh)
                pygame.draw.rect(surf, t["modal_section"], box, border_radius=7)
                surf.blit(self.ui_bold.render(sec_hdr, True, t["accent_fluent"]), (box.x + 12, box.y + 7))
                ly = box.y + 30
                for wl in wrapped:
                    surf.blit(self.ui_font.render(wl, True, t["text_fg"]), (box.x + 12, ly))
                    ly += 20
            cy += bh + 8

        if self.modal_max_scroll_px > 0 and total_h > 0:
            sb_h = max(30, int(content_h * content_h / total_h))
            sb_y = content_y0 + int((content_h - sb_h) * (self.modal_scroll_px / self.modal_max_scroll_px))
            pygame.draw.rect(surf, t["toolbar_border"], (content_rect.right - 6, sb_y, 4, sb_h), border_radius=2)

        surf.set_clip(prev_clip)

    # ── Bottom Status Bar ─────────────────────────────────────────────────────

    def _draw_status(
        self,
        surf: pygame.Surface,
        t: dict[str, tuple[int, int, int]],
        buf: TextBuffer,
        sm: OttentosStateMachine,
        win_w: int,
        win_h: int,
    ) -> None:
        y0 = win_h - STATUS_H
        pygame.draw.rect(surf, t["status_bg"], (0, y0, win_w, STATUS_H))
        pygame.draw.line(surf, t["toolbar_border"], (0, y0), (win_w, y0), 1)

        now = pygame.time.get_ticks()
        if self.flash_msg and now < self.flash_until_ms:
            left_txt = self.flash_msg
        elif buf.copy_mode == "section":
            left_txt = (
                f"COPY SECTION: Start=«{buf.section_start.text}» -> click END word (Esc cancels)"
                if buf.section_start
                else "COPY SECTION: Click START word of section (Esc cancels)"
            )
        elif buf.copy_mode == "series":
            left_txt = f"PICK WORDS ({len(buf.picked_words)} chosen): Click words in order, then press Enter to copy (Esc cancels)"
        elif sm.active is not None:
            rec = sm.current_record()
            if rec is not None:
                left_txt = f"Active: [{rec.glyph}] {rec.cp} · {rec.label} · cue \"{rec.cue}\"  │  {sm.last_status_note}"
            else:
                left_txt = sm.last_status_note
        else:
            fname = buf.filepath.name if buf.filepath else "scratch.gk"
            star = " *" if buf.modified else ""
            left_txt = (
                f"{fname}{star}  Ln {buf.row + 1}, Col {buf.col + 1} [{buf.nav_mode.upper()}]  │  "
                f"Arrows=Move (2x tap edge wraps) · F2=Char/Word · F7=TTL · F8=11Labs+Lex · F6=Mic"
            )

        right_txt = f"Key: {self.last_raw_key_desc}"
        ls = self.ui_small.render(left_txt, True, t["status_fg"])
        rs = self.ui_small.render(right_txt, True, t["gutter_fg"])
        surf.blit(ls, (12, y0 + (STATUS_H - ls.get_height()) // 2))
        if ls.get_width() + rs.get_width() + 36 < win_w:
            surf.blit(rs, (win_w - rs.get_width() - 12, y0 + (STATUS_H - rs.get_height()) // 2))

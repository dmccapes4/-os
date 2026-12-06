"""Pygame UI renderer: Top Toolbar, Inverted Compose Cell, and 3x3 Breath x Cadence HUD."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import pygame

from buffer import TextBuffer
from state_machine import OttentosStateMachine
from validator import CADENCES_3X3, ONSETS_3X3, MatrixValidator

MONO_FONT_CANDIDATES = (
    "/usr/share/fonts/opentype/fira/FiraMono-Regular.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
)
UI_FONT_CANDIDATES = (
    "/usr/share/fonts/opentype/fira/FiraSans-Medium.otf",
    "/usr/share/fonts/opentype/fira/FiraSans-Regular.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)

THEMES: dict[str, dict[str, tuple[int, int, int]]] = {
    "dark": {
        "bg": (19, 23, 32),
        "gutter_bg": (25, 31, 43),
        "gutter_fg": (102, 116, 145),
        "toolbar_bg": (28, 35, 49),
        "toolbar_border": (48, 59, 82),
        "btn_bg": (40, 50, 70),
        "btn_hover": (56, 70, 96),
        "btn_fg": (228, 233, 242),
        "text_fg": (236, 240, 248),
        "caret": (235, 180, 90),
        "inv_bg": (246, 239, 224),
        "inv_fg": (17, 21, 30),
        "inv_border": (235, 180, 90),
        "hud_bg": (23, 29, 41),
        "hud_card": (31, 39, 55),
        "hud_muted": (95, 108, 134),
        "accent_fluent": (224, 159, 62),
        "accent_preview": (72, 187, 210),
        "accent_on": (68, 179, 126),
        "status_bg": (15, 19, 27),
        "status_fg": (196, 206, 224),
    },
    "parchment": {
        "bg": (246, 241, 229),
        "gutter_bg": (235, 228, 211),
        "gutter_fg": (132, 120, 98),
        "toolbar_bg": (226, 217, 196),
        "toolbar_border": (196, 184, 158),
        "btn_bg": (212, 201, 176),
        "btn_hover": (196, 184, 156),
        "btn_fg": (36, 32, 26),
        "text_fg": (28, 25, 20),
        "caret": (168, 74, 36),
        "inv_bg": (28, 34, 48),
        "inv_fg": (250, 246, 236),
        "inv_border": (168, 74, 36),
        "hud_bg": (237, 230, 214),
        "hud_card": (226, 217, 198),
        "hud_muted": (146, 134, 112),
        "accent_fluent": (186, 104, 28),
        "accent_preview": (34, 118, 148),
        "accent_on": (44, 132, 84),
        "status_bg": (218, 208, 186),
        "status_fg": (48, 42, 34),
    },
}

TOOLBAR_H = 48
STATUS_H = 30
GUTTER_W = 56
HUD_W = 356


def _pick_font_path(candidates: tuple[str, ...]) -> str | None:
    for p in candidates:
        if Path(p).exists():
            return p
    return None


@dataclass
class ToolbarButton:
    action_id: str
    label: str
    rect: pygame.Rect
    badge_color: tuple[int, int, int] | None = None


class EditorUI:
    def __init__(self, validator: MatrixValidator) -> None:
        self.validator = validator
        self.theme_name: str = "dark"
        self.font_size: int = 26
        self.show_hud: bool = True
        self.greek_mode: bool = True  # True = gr+simple, False = raw English
        self.last_raw_key_desc: str = "None"
        self.flash_msg: str = ""
        self.flash_until_ms: int = 0
        self.reference_base: str = "α"

        self._mono_path = _pick_font_path(MONO_FONT_CANDIDATES)
        self._ui_path = _pick_font_path(UI_FONT_CANDIDATES)
        self._rebuild_fonts()
        self.buttons: list[ToolbarButton] = []

    def _load_font(self, path: str | None, size: int, fallback: str) -> pygame.font.Font:
        if path is not None:
            return pygame.font.Font(path, size)
        return pygame.font.SysFont(fallback, size)

    def _rebuild_fonts(self) -> None:
        self.editor_font = self._load_font(self._mono_path, self.font_size, "monospace")
        self.hud_glyph_font = self._load_font(self._mono_path, 22, "monospace")
        self.ui_font = self._load_font(self._ui_path, 15, "sans")
        self.ui_small = self._load_font(self._ui_path, 13, "sans")
        self.line_h = max(int(self.font_size * 1.48), self.editor_font.get_linesize() + 6)
        self.char_w = max(10, self.editor_font.size("α")[0])

    def adjust_font_size(self, delta: int) -> None:
        new_sz = max(16, min(44, self.font_size + delta))
        if new_sz != self.font_size:
            self.font_size = new_sz
            self._rebuild_fonts()

    def toggle_theme(self) -> None:
        self.theme_name = "parchment" if self.theme_name == "dark" else "dark"

    def set_flash(self, msg: str, duration_ms: int = 2200) -> None:
        self.flash_msg = msg
        self.flash_until_ms = pygame.time.get_ticks() + duration_ms

    def visible_editor_rows(self, win_h: int) -> int:
        usable = max(self.line_h, win_h - TOOLBAR_H - STATUS_H - 16)
        return max(1, usable // self.line_h)

    def hit_test_toolbar(self, pos: tuple[int, int]) -> str | None:
        for b in self.buttons:
            if b.rect.collidepoint(pos):
                return b.action_id
        return None

    def pixel_to_caret(self, pos: tuple[int, int], buf: TextBuffer, win_w: int) -> tuple[int, int] | None:
        x, y = pos
        ed_right = win_w - (HUD_W if self.show_hud else 0)
        if y < TOOLBAR_H or y >= pygame.display.get_surface().get_height() - STATUS_H:
            return None
        if x < GUTTER_W or x >= ed_right:
            return None
        clicked_row = buf.scroll_row + (y - TOOLBAR_H - 8) // self.line_h
        clicked_row = max(0, min(len(buf.lines) - 1, clicked_row))
        line = buf.lines[clicked_row]
        rel_x = x - (GUTTER_W + 12)
        if rel_x <= 0 or not line:
            return (clicked_row, 0)
        # Measure prefix widths cleanly for accurate proportional/mono glyph placement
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
        numlock_on: bool,
        mouse_pos: tuple[int, int],
    ) -> None:
        t = THEMES[self.theme_name]
        win_w, win_h = surf.get_size()
        surf.fill(t["bg"])

        if sm.active is not None:
            self.reference_base = sm.active.base

        self._draw_toolbar(surf, t, sm, numlock_on, mouse_pos, win_w)
        ed_w = win_w - (HUD_W if self.show_hud and win_w >= 760 else 0)
        self._draw_editor(surf, t, buf, sm, ed_w, win_h)
        if ed_w < win_w:
            self._draw_hud(surf, t, sm, ed_w, win_w - ed_w, win_h)
        self._draw_status(surf, t, buf, sm, win_w, win_h)

    def _draw_toolbar(
        self,
        surf: pygame.Surface,
        t: dict[str, tuple[int, int, int]],
        sm: OttentosStateMachine,
        numlock_on: bool,
        mouse_pos: tuple[int, int],
        win_w: int,
    ) -> None:
        pygame.draw.rect(surf, t["toolbar_bg"], (0, 0, win_w, TOOLBAR_H))
        pygame.draw.line(surf, t["toolbar_border"], (0, TOOLBAR_H - 1), (win_w, TOOLBAR_H - 1), 1)

        specs: list[tuple[str, str, tuple[int, int, int] | None]] = [
            ("new", "New", None),
            ("save", "Save", None),
            ("copy", "Copy UTF-8", None),
            (
                "toggle_compose",
                "COMPOSE: ON" if sm.compose_armed else "COMPOSE: OFF",
                t["accent_on"] if sm.compose_armed else None,
            ),
            (
                "numlock_info",
                "NUMLK: FLUENT (KP_1..9)" if numlock_on else "NUMLK: PREVIEW (KP_Nav)",
                t["accent_fluent"] if numlock_on else t["accent_preview"],
            ),
            (
                "toggle_lang",
                f"gr+simple · {'Smart ς' if sm.smart_sigma else 'Raw σ'}" if self.greek_mode else "ENG (ASCII)",
                t["accent_on"] if self.greek_mode else None,
            ),
            ("toggle_sigma", "ς Auto" if sm.smart_sigma else "ς Manual", None),
            ("toggle_hud", "3×3 HUD", t["accent_on"] if self.show_hud else None),
            ("font_dec", "A-", None),
            ("font_inc", f"A+ ({self.font_size})", None),
            ("toggle_theme", "Theme", None),
        ]

        self.buttons = []
        x = 10
        for action_id, label, badge in specs:
            tw, th = self.ui_font.size(label)
            bw = tw + 18
            if x + bw > win_w - 8:
                break
            rect = pygame.Rect(x, 8, bw, TOOLBAR_H - 16)
            hovered = rect.collidepoint(mouse_pos)
            fill = badge if badge is not None else (t["btn_hover"] if hovered else t["btn_bg"])
            fg = (18, 22, 28) if badge is not None else t["btn_fg"]
            pygame.draw.rect(surf, fill, rect, border_radius=6)
            lbl_surf = self.ui_font.render(label, True, fg)
            surf.blit(lbl_surf, (rect.x + 9, rect.y + (rect.height - th) // 2))
            self.buttons.append(ToolbarButton(action_id, label, rect, badge))
            x += bw + 6

    def _draw_editor(
        self,
        surf: pygame.Surface,
        t: dict[str, tuple[int, int, int]],
        buf: TextBuffer,
        sm: OttentosStateMachine,
        ed_w: int,
        win_h: int,
    ) -> None:
        body_y = TOOLBAR_H
        body_h = win_h - TOOLBAR_H - STATUS_H
        pygame.draw.rect(surf, t["gutter_bg"], (0, body_y, GUTTER_W, body_h))
        pygame.draw.line(surf, t["toolbar_border"], (GUTTER_W, body_y), (GUTTER_W, body_y + body_h), 1)

        vis_rows = self.visible_editor_rows(win_h)
        buf.ensure_caret_visible(vis_rows)

        clip_prev = surf.get_clip()
        surf.set_clip(pygame.Rect(0, body_y, ed_w, body_h))

        text_x0 = GUTTER_W + 12
        active_pill_anchor: tuple[int, int] | None = None

        for idx in range(vis_rows + 1):
            line_idx = buf.scroll_row + idx
            if line_idx >= len(buf.lines):
                break
            y = body_y + 8 + idx * self.line_h

            # Line number
            ln_surf = self.ui_small.render(str(line_idx + 1), True, t["gutter_fg"])
            surf.blit(ln_surf, (GUTTER_W - ln_surf.get_width() - 10, y + (self.line_h - ln_surf.get_height()) // 2))

            line_str = buf.lines[line_idx]
            if line_idx != buf.row:
                if line_str:
                    s = self.editor_font.render(line_str, True, t["text_fg"])
                    surf.blit(s, (text_x0, y))
                continue

            # Current caret row: split before caret and after caret
            prefix = line_str[: buf.col]
            suffix = line_str[buf.col :]
            cur_x = text_x0

            if prefix:
                ps = self.editor_font.render(prefix, True, t["text_fg"])
                surf.blit(ps, (cur_x, y))
                cur_x += ps.get_width()

            if sm.active is not None:
                # Draw INVERTED-COLOR OVERWRITE/PREVIEW CELL inline right at the caret!
                glyph = sm.current_glyph()
                gs = self.editor_font.render(glyph, True, t["inv_fg"])
                cell_w = max(self.char_w + 10, gs.get_width() + 10)
                cell_rect = pygame.Rect(cur_x, y - 1, cell_w, self.line_h - 2)
                pygame.draw.rect(surf, t["inv_bg"], cell_rect, border_radius=4)
                pygame.draw.rect(surf, t["inv_border"], cell_rect, width=2, border_radius=4)
                surf.blit(gs, (cur_x + (cell_w - gs.get_width()) // 2, y))
                active_pill_anchor = (cur_x, y + self.line_h + 2)
                cur_x += cell_w + 2
            else:
                # Standard blinking bar caret
                if (pygame.time.get_ticks() // 530) % 2 == 0:
                    pygame.draw.rect(surf, t["caret"], (cur_x, y + 2, 2, self.line_h - 6))

            if suffix:
                ss = self.editor_font.render(suffix, True, t["text_fg"])
                surf.blit(ss, (cur_x, y))

        # When in PREVIEW mode with an active vowel, draw floating legal-only preview ring strip
        if sm.active is not None and sm.preview_mode and active_pill_anchor is not None:
            ring = sm.current_preview_ring()
            if ring:
                cur_rec = sm.current_record()
                parts = [f"[{r.glyph}]" if r == cur_rec else r.glyph for r in ring[:10]]
                ring_txt = "‹ " + " · ".join(parts) + (" … ›" if len(ring) > 10 else " ›")
                rs = self.hud_glyph_font.render(ring_txt, True, t["btn_fg"])
                px = min(max(text_x0, active_pill_anchor[0]), max(text_x0, ed_w - rs.get_width() - 24))
                py = min(active_pill_anchor[1], body_y + body_h - rs.get_height() - 12)
                pill = pygame.Rect(px, py, rs.get_width() + 16, rs.get_height() + 8)
                pygame.draw.rect(surf, t["toolbar_bg"], pill, border_radius=6)
                pygame.draw.rect(surf, t["accent_preview"], pill, width=1, border_radius=6)
                surf.blit(rs, (pill.x + 8, pill.y + 4))

        surf.set_clip(clip_prev)

    def _draw_hud(
        self,
        surf: pygame.Surface,
        t: dict[str, tuple[int, int, int]],
        sm: OttentosStateMachine,
        x0: int,
        w: int,
        win_h: int,
    ) -> None:
        body_y = TOOLBAR_H
        body_h = win_h - TOOLBAR_H - STATUS_H
        pygame.draw.rect(surf, t["hud_bg"], (x0, body_y, w, body_h))
        pygame.draw.line(surf, t["toolbar_border"], (x0, body_y), (x0, body_y + body_h), 1)

        base = sm.active.base if sm.active is not None else self.reference_base
        pos = sm.active.word_position if sm.active is not None else "initial"
        cur_rec = sm.current_record()
        iota_on = bool(cur_rec.iota_sub) if cur_rec is not None else False

        pad = x0 + 14
        y = body_y + 12

        hdr = f"ACTIVE NUCLEUS: {base} ({pos})" if sm.active else f"REFERENCE LATTICE: {base} (idle)"
        surf.blit(self.ui_font.render(hdr, True, t["btn_fg"]), (pad, y))
        y += 24

        if sm.active is not None:
            layers_desc = ", ".join(f"{a}={v}" for a, v in sm.active.committed_layers) or "∅"
            w_desc = f"{sm.active.working_layer[0]}={sm.active.working_layer[1]}" if sm.active.working_layer else "∅"
            surf.blit(self.ui_small.render(f"Stack: [{layers_desc}]  Working: {w_desc}", True, t["gutter_fg"]), (pad, y))
        else:
            surf.blit(self.ui_small.render("Type any Greek vowel (α ε η ι ο υ ω ρ) to compose", True, t["gutter_fg"]), (pad, y))
        y += 26

        # 3x3 ONSET x CADENCE Grid
        surf.blit(self.ui_small.render("3×3 ONSET × CADENCE (— = strict no-op)", True, t["accent_fluent"]), (pad, y))
        y += 20

        col_headers = [("Sm (/)", "smooth"), ("Ro (*)", "rough"), ("Dia (5)", "diaeresis")]
        row_headers = [("Grv (4)", "grave"), ("Cir (8)", "circumflex"), ("Acu (6)", "acute")]
        grid = self.validator.grid_3x3(base, iota_sub=iota_on, word_position=pos)

        label_w = 64
        cell_w = 78
        cell_h = 40

        for ci, (chdr, _) in enumerate(col_headers):
            cs = self.ui_small.render(chdr, True, t["gutter_fg"])
            surf.blit(cs, (pad + label_w + ci * (cell_w + 6) + (cell_w - cs.get_width()) // 2, y))
        y += 20

        for rlabel, cad in row_headers:
            rs = self.ui_small.render(rlabel, True, t["gutter_fg"])
            surf.blit(rs, (pad, y + (cell_h - rs.get_height()) // 2))
            for ci, (_, ons) in enumerate(col_headers):
                cx = pad + label_w + ci * (cell_w + 6)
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
        # Series 1 (Medial cadence only) & Series 2 (Onset only) & KP_2 Iota Subscript
        s1 = self.validator.series1_medial(base, iota_sub=iota_on, word_position=pos)
        s2 = self.validator.series2_onset(base, iota_sub=iota_on, word_position=pos)
        s1_str = "  ".join(
            f"{lbl}: {s1[k].glyph if s1[k] else '—'}"
            for lbl, k in (("4", "grave"), ("8", "circumflex"), ("6", "acute"))
        )
        s2_str = "  ".join(
            f"{lbl}: {s2[k].glyph if s2[k] else '—'}"
            for lbl, k in (("/", "smooth"), ("*", "rough"), ("5", "diaeresis"))
        )
        surf.blit(self.ui_small.render("Series 1 (Medial Cadence):", True, t["gutter_fg"]), (pad, y))
        y += 18
        surf.blit(self.hud_glyph_font.render(s1_str, True, t["text_fg"]), (pad, y))
        y += 30

        surf.blit(self.ui_small.render("Series 2 (Onset Only):", True, t["gutter_fg"]), (pad, y))
        y += 18
        surf.blit(self.hud_glyph_font.render(s2_str, True, t["text_fg"]), (pad, y))
        y += 30

        sub_rec = self.validator.resolve(
            base,
            cur_rec.onset if cur_rec else "none",
            cur_rec.cadence if cur_rec else "none",
            True,
            pos,
        )
        if iota_on and cur_rec is not None:
            sub_txt = f"KP_2 Iota Subscript: {cur_rec.glyph} [ACTIVE]"
        elif sub_rec is not None:
            sub_txt = f"KP_2 Iota Subscript: → {sub_rec.glyph}"
        else:
            sub_txt = "KP_2 Iota Subscript: — (no-op)"
        surf.blit(self.ui_font.render(sub_txt, True, t["btn_fg"] if sub_rec else t["hud_muted"]), (pad, y))
        y += 28

        # Compact Keypad Guide
        guide = [
            "KP_+ Add Layer  ·  KP_- Undo  ·  KP_Enter Output",
            "NumLock OFF (Preview): Home=Reset · Ins=Stack",
            "PgUp/PgDn=Cycle Legal · End=Freeze · R_Ctrl=Arm",
        ]
        for gline in guide:
            if y + 16 < body_y + body_h:
                surf.blit(self.ui_small.render(gline, True, t["gutter_fg"]), (pad, y))
                y += 17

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
        elif sm.active is not None:
            rec = sm.current_record()
            if rec is not None:
                left_txt = f"Active: [{rec.glyph}] {rec.cp} · {rec.label} · cue \"{rec.cue}\"  │  {sm.last_status_note}"
            else:
                left_txt = sm.last_status_note
        else:
            fname = buf.filepath.name if buf.filepath else "scratch.gk"
            star = " *" if buf.modified else ""
            left_txt = f"{fname}{star}  Ln {buf.row + 1}, Col {buf.col + 1}  │  {sm.last_status_note}"

        right_txt = f"Key: {self.last_raw_key_desc}"
        ls = self.ui_small.render(left_txt, True, t["status_fg"])
        rs = self.ui_small.render(right_txt, True, t["gutter_fg"])
        surf.blit(ls, (12, y0 + (STATUS_H - ls.get_height()) // 2))
        if ls.get_width() + rs.get_width() + 36 < win_w:
            surf.blit(rs, (win_w - rs.get_width() - 12, y0 + (STATUS_H - rs.get_height()) // 2))

#!/usr/bin/env python3
"""Koine Greek Reader for GPi Case 2W (640x480, English UI, Gamepad + Keyboard)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import unicodedata

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

from audio import KoineAudioPlayer
from lattice import CADENCES_3X3, ONSETS_3X3, PolytonicLattice
from morphology import (
    analyze_greek_char,
    analyze_word_diacritics,
    decode_morphgnt,
    transliterate_koine,
)
from sync_client import PassageDoc, ReaderStore, TokenEntry

SCREEN_W = 640
SCREEN_H = 480

# GPi Case 2W physical button numbers on Xbox360 xpad (/dev/input/js0):
# Physical faceplate follows Game Boy / Nintendo layout:
BTN_B = 0       # South (physical B): Back / Dismiss / Cancel
BTN_A = 1       # East  (physical A): Inspect / Confirm / Play
BTN_Y = 2       # West  (physical Y): WORD <-> CHAR mode / Bookmark to Study Feed
BTN_X = 3       # North (physical X): Pick Words / Alternate TTS / Toggle Iota Sub
BTN_L = 4       # Left shoulder: Prev chapter / Prev vowel base
BTN_R = 5       # Right shoulder: Next chapter / Next vowel base
BTN_SELECT = 6  # Select: Quick English Menu
BTN_START = 7   # Start: Speak active Greek word/letter immediately
BTN_HOME = 8    # Home / Mode: Quick return to App Launcher

GREEK_SERIF_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
)
GREEK_SERIF_BOLD_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
)
UI_SANS_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
UI_SANS_BOLD_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)

COL_BG = (15, 20, 30)
COL_HEADER = (23, 31, 46)
COL_SUBBAR = (20, 27, 40)
COL_CARD = (27, 36, 54)
COL_CARD_HI = (36, 50, 74)
COL_BORDER = (56, 74, 106)
COL_TEXT = (238, 242, 249)
COL_MUTED = (150, 166, 194)
COL_VERSE = (108, 158, 225)
COL_GOLD = (238, 186, 82)
COL_TEAL = (64, 196, 188)
COL_GREEN = (76, 190, 128)
COL_ORANGE = (232, 142, 68)


def pick_font(paths: tuple[str, ...], size: int) -> pygame.font.Font:
    for p in paths:
        if Path(p).is_file():
            return pygame.font.Font(p, size)
    return pygame.font.SysFont("sans", size)


def wrap_text(font: pygame.font.Font, text: str, max_w: int) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        if font.size(cand)[0] <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


class KoineReaderApp:
    def __init__(self, store: ReaderStore, initial_view: str = "reader") -> None:
        self.store = store
        self.audio = KoineAudioPlayer(store.audio_dir)
        self.lattice = PolytonicLattice()

        self.f_greek = pick_font(GREEK_SERIF_CANDIDATES, 24)
        self.f_greek_lg = pick_font(GREEK_SERIF_BOLD_CANDIDATES, 28)
        self.f_greek_sm = pick_font(GREEK_SERIF_CANDIDATES, 19)
        self.f_ui = pick_font(UI_SANS_CANDIDATES, 14)
        self.f_ui_b = pick_font(UI_SANS_BOLD_CANDIDATES, 14)
        self.f_ui_lg = pick_font(UI_SANS_BOLD_CANDIDATES, 17)
        self.f_ui_xs = pick_font(UI_SANS_CANDIDATES, 12)

        self.passages = self.store.list_passages()
        self.passage_idx = 0
        self.doc: PassageDoc | None = None
        self.flat_tokens: list[tuple[int, int, TokenEntry]] = []  # (verse_idx, tok_in_verse, TokenEntry)
        self.cursor_idx = 0
        self.char_idx = 0
        self.char_mode = False
        self.pick_mode = False
        self.picked_indices: list[int] = []
        self.scroll_y = 0

        # Active view: "reader" | "lexicon" | "study" | "lattice" | "menu" | "passages"
        self.view = initial_view
        self.modal_scroll = 0
        self.study_cards = self.store.list_study_feed()
        self.study_idx = 0
        self.menu_idx = 0
        self.passage_pick_idx = 0
        self.lattice_results: list[dict[str, str]] = []
        self.status_msg = "D-Pad: Move · A: English Lexicon · Start: Speak Greek · Select: Menu"

        bm = self.store.load_bookmark()
        if bm is not None:
            bm_doc, _, bm_tok = bm
            for i, (did, _, _) in enumerate(self.passages):
                if did == bm_doc:
                    self.passage_idx = i
                    break
            self._load_passage_by_index(self.passage_idx)
            if self.flat_tokens:
                self.cursor_idx = max(0, min(len(self.flat_tokens) - 1, bm_tok))
        else:
            self._load_passage_by_index(0)
        if self.view == "lattice":
            self._refresh_lattice_search()
        if self.view == "lattice":
            self._refresh_lattice_search()

    def _load_passage_by_index(self, idx: int) -> None:
        if not self.passages:
            return
        self.passage_idx = idx % len(self.passages)
        doc_id = self.passages[self.passage_idx][0]
        self.doc = self.store.load_passage(doc_id)
        self.flat_tokens = []
        if self.doc is not None:
            for vi, v in enumerate(self.doc.verses):
                toks = v["tokens"]
                assert isinstance(toks, list)
                for ti, tok in enumerate(toks):
                    self.flat_tokens.append((vi, ti, tok))
        self.cursor_idx = 0
        self.char_idx = 0
        self.picked_indices.clear()
        self.scroll_y = 0
        if self.doc:
            self.status_msg = f"{self.doc.title_en}: {self.doc.subtitle_en}"

    def active_token(self) -> TokenEntry | None:
        if not self.flat_tokens:
            return None
        return self.flat_tokens[self.cursor_idx][2]

    def active_char(self) -> str:
        tok = self.active_token()
        if tok is None or not tok.word:
            return "α"
        idx = max(0, min(len(tok.word) - 1, self.char_idx))
        return tok.word[idx]

    def save_progress(self) -> None:
        if self.doc is not None and self.flat_tokens:
            vi, _, _ = self.flat_tokens[self.cursor_idx]
            self.store.save_bookmark(self.doc.doc_id, vi, self.cursor_idx)

    # ------------------------- Input Handling -------------------------

    def handle_direction(self, dx: int, dy: int) -> None:
        if self.view == "reader":
            self._move_reader_cursor(dx, dy)
        elif self.view == "lexicon":
            self.modal_scroll = max(0, self.modal_scroll + dy * 36)
        elif self.view == "study":
            if self.study_cards and dy != 0:
                self.study_idx = (self.study_idx + dy) % len(self.study_cards)
        elif self.view == "lattice":
            self.lattice.move_grid(dy, dx)
            self._refresh_lattice_search()
        elif self.view == "menu":
            if dy != 0:
                self.menu_idx = (self.menu_idx + dy) % 6
        elif self.view == "passages":
            if self.passages and dy != 0:
                self.passage_pick_idx = (self.passage_pick_idx + dy) % len(self.passages)

    def _move_reader_cursor(self, dx: int, dy: int) -> None:
        if not self.flat_tokens:
            return
        if dx != 0:
            if self.char_mode:
                tok = self.active_token()
                assert tok is not None
                new_ci = self.char_idx + dx
                if 0 <= new_ci < len(tok.word):
                    self.char_idx = new_ci
                elif dx > 0 and self.cursor_idx + 1 < len(self.flat_tokens):
                    self.cursor_idx += 1
                    self.char_idx = 0
                elif dx < 0 and self.cursor_idx > 0:
                    self.cursor_idx -= 1
                    prev_tok = self.active_token()
                    self.char_idx = max(0, len(prev_tok.word) - 1) if prev_tok else 0
            else:
                self.cursor_idx = max(0, min(len(self.flat_tokens) - 1, self.cursor_idx + dx))
                self.char_idx = 0
        if dy != 0:
            # Step roughly one visual line (~6 words) up or down
            step = 6 * dy
            self.cursor_idx = max(0, min(len(self.flat_tokens) - 1, self.cursor_idx + step))
            self.char_idx = 0
        self._update_reader_status()

    def _update_reader_status(self) -> None:
        tok = self.active_token()
        if tok is None:
            return
        if self.char_mode:
            info = analyze_greek_char(self.active_char())
            self.status_msg = (
                f"CHAR «{info['glyph']}» ({info['letter_name']}, '{info['sound_cue']}') · "
                f"A: Details · Start: Speak"
            )
        else:
            lex = self.store.lookup_lemma(tok.lemma)
            gloss = lex["gloss"] if lex and lex.get("gloss") else tok.lemma
            morph = decode_morphgnt(tok.pos, tok.parse)
            self.status_msg = f"«{tok.word}» = {gloss}  [{morph.short_parse}]"

    def handle_button(self, btn: int) -> bool:
        """Return False if app should exit back to Launcher."""
        if btn == BTN_HOME:
            self.save_progress()
            self.audio.stop()
            return False

        if btn == BTN_SELECT:
            if self.view == "menu":
                self.view = "reader"
            else:
                self.menu_idx = 0
                self.view = "menu"
            return True

        if self.view == "menu":
            return self._handle_menu_button(btn)
        if self.view == "passages":
            return self._handle_passages_button(btn)
        if self.view == "lexicon":
            return self._handle_lexicon_button(btn)
        if self.view == "study":
            return self._handle_study_button(btn)
        if self.view == "lattice":
            return self._handle_lattice_button(btn)
        return self._handle_reader_button(btn)

    def _handle_reader_button(self, btn: int) -> bool:
        tok = self.active_token()
        if btn == BTN_A and tok is not None:
            if self.pick_mode:
                if self.cursor_idx in self.picked_indices:
                    self.picked_indices.remove(self.cursor_idx)
                else:
                    self.picked_indices.append(self.cursor_idx)
                phrase = " ".join(self.flat_tokens[i][2].word for i in self.picked_indices)
                self.status_msg = f"Picked ({len(self.picked_indices)}): {phrase or 'none'} (Start=Speak, B=Clear)"
            else:
                self.modal_scroll = 0
                self.view = "lexicon"
        elif btn == BTN_B:
            if self.pick_mode or self.picked_indices:
                self.pick_mode = False
                self.picked_indices.clear()
                self.status_msg = "Cleared word selection"
            else:
                self.audio.stop()
        elif btn == BTN_Y:
            self.char_mode = not self.char_mode
            self.char_idx = 0
            self._update_reader_status()
        elif btn == BTN_X:
            self.pick_mode = not self.pick_mode
            if not self.pick_mode:
                self.picked_indices.clear()
            self.status_msg = (
                "PICK WORDS ON: Press A on words in order, Start to speak phrase, B to exit"
                if self.pick_mode
                else "PICK WORDS OFF"
            )
        elif btn == BTN_START and tok is not None:
            if self.pick_mode and self.picked_indices:
                phrase = " ".join(self.flat_tokens[i][2].word for i in self.picked_indices)
                src = self.audio.speak(phrase)
                self.status_msg = f"Speaking phrase ({src})"
            elif self.char_mode:
                ch = self.active_char()
                src = self.audio.speak(ch)
                self.status_msg = f"Speaking «{ch}» ({src})"
            else:
                src = self.audio.speak(tok.word, lemma=tok.lemma)
                self.status_msg = f"Speaking «{tok.word}» ({src})"
        elif btn == BTN_L:
            self.save_progress()
            self._load_passage_by_index(self.passage_idx - 1)
        elif btn == BTN_R:
            self.save_progress()
            self._load_passage_by_index(self.passage_idx + 1)
        return True

    def _handle_lexicon_button(self, btn: int) -> bool:
        tok = self.active_token()
        if btn == BTN_B:
            self.view = "reader"
        elif btn in (BTN_A, BTN_START) and tok is not None:
            target = self.active_char() if self.char_mode else tok.word
            src = self.audio.speak(target, lemma=tok.lemma, prefer_cached=True, voice="grc")
            self.status_msg = f"Audio: {src}"
        elif btn == BTN_X and tok is not None:
            target = self.active_char() if self.char_mode else tok.word
            src = self.audio.speak(target, lemma=tok.lemma, prefer_cached=False, voice="el")
            self.status_msg = f"Modern/Hellenistic TTS: {src}"
        elif btn == BTN_Y and tok is not None:
            if self.char_mode:
                info = analyze_greek_char(self.active_char())
                marks_txt = "; ".join(f"{m[0]} ({m[1]})" for m in info["marks"]) or "Bare letter"
                self.store.save_study_card(
                    kind="CHAR · Saved",
                    greek=f"{info['glyph']} ({info['letter_name']})",
                    title=f"Letter {info['glyph']} — sound '{info['sound_cue']}'",
                    cue=str(info["sound_desc"]),
                    detail=marks_txt,
                    speak=str(info["glyph"]),
                )
                self.status_msg = f"Saved «{info['glyph']}» to Study Feed"
            else:
                lex = self.store.lookup_lemma(tok.lemma) or {}
                gloss = lex.get("gloss", tok.lemma)
                morph = decode_morphgnt(tok.pos, tok.parse)
                self.store.save_study_card(
                    kind=f"WORD · {self.doc.title_en if self.doc else 'NT'} {tok.verse}",
                    greek=f"{tok.word} ({tok.lemma}) — {gloss}",
                    title=f"{tok.lemma}: {gloss}",
                    cue=f"{morph.short_parse} · Pronounced '{transliterate_koine(tok.word)}'",
                    detail="; ".join(morph.english_notes),
                    speak=tok.word,
                )
                self.status_msg = f"Saved «{tok.word}» to Study Feed!"
            self.study_cards = self.store.list_study_feed()
        return True

    def _handle_study_button(self, btn: int) -> bool:
        if btn == BTN_B:
            self.view = "reader"
        elif btn in (BTN_A, BTN_START) and self.study_cards:
            card = self.study_cards[self.study_idx]
            src = self.audio.speak(card["speak"])
            self.status_msg = f"Playing «{card['speak']}» ({src})"
        elif btn == BTN_X and self.study_cards:
            card = self.study_cards[self.study_idx]
            src = self.audio.speak(card["speak"], prefer_cached=False, voice="el")
            self.status_msg = f"Playing Hellenistic «{card['speak']}» ({src})"
        return True

    def _handle_lattice_button(self, btn: int) -> bool:
        if btn == BTN_B:
            if self.lattice.query_buffer:
                self.lattice.backspace_query()
                self._refresh_lattice_search()
            else:
                self.view = "reader"
        elif btn == BTN_L:
            self.lattice.cycle_base(-1)
            self._refresh_lattice_search()
        elif btn == BTN_R:
            self.lattice.cycle_base(+1)
            self._refresh_lattice_search()
        elif btn == BTN_Y:
            self.lattice.apply_kp_token("KP_2")
            self._refresh_lattice_search()
        elif btn == BTN_X:
            self.lattice.onset, self.lattice.cadence, self.lattice.iota_sub = "none", "none", False
            self._refresh_lattice_search()
        elif btn == BTN_A:
            self.lattice.commit_to_query()
            self._refresh_lattice_search()
        elif btn == BTN_START:
            rec = self.lattice.current_record()
            target = self.lattice.query_buffer or (rec.glyph if rec else "α")
            self.audio.speak(target)
        return True

    def _refresh_lattice_search(self) -> None:
        q = self.lattice.query_buffer
        if not q:
            rec = self.lattice.current_record()
            q = rec.glyph if rec else self.lattice.current_base
        self.lattice_results = self.store.search_lexicon(q, limit=6)

    def _handle_passages_button(self, btn: int) -> bool:
        if btn == BTN_B:
            self.view = "reader"
        elif btn == BTN_A and self.passages:
            self.save_progress()
            self._load_passage_by_index(self.passage_pick_idx)
            self.view = "reader"
        return True

    def _handle_menu_button(self, btn: int) -> bool:
        if btn == BTN_B:
            self.view = "reader"
            return True
        if btn != BTN_A:
            return True
        if self.menu_idx == 0:
            self.view = "reader"
        elif self.menu_idx == 1:
            self.passage_pick_idx = self.passage_idx
            self.view = "passages"
        elif self.menu_idx == 2:
            self.study_cards = self.store.list_study_feed()
            self.study_idx = 0
            self.view = "study"
        elif self.menu_idx == 3:
            self._refresh_lattice_search()
            self.view = "lattice"
        elif self.menu_idx == 4:
            try:
                msg = self.store.sync_from_https()
            except Exception as exc:
                msg = f"Sync error: {exc}"
            self.status_msg = msg
            self.view = "reader"
        elif self.menu_idx == 5:
            self.save_progress()
            self.audio.stop()
            return False
        return True

    # ------------------------- Rendering (640x480) -------------------------

    def render(self, surf: pygame.Surface) -> None:
        surf.fill(COL_BG)
        if self.view == "reader":
            self._render_reader(surf)
        elif self.view == "lexicon":
            self._render_lexicon_modal(surf)
        elif self.view == "study":
            self._render_study_feed(surf)
        elif self.view == "lattice":
            self._render_lattice(surf)
        elif self.view == "passages":
            self._render_passages(surf)
        elif self.view == "menu":
            self._render_reader(surf)
            self._render_quick_menu(surf)

    def _draw_top_bar(self, surf: pygame.Surface, title: str, right_badge: str, badge_col: tuple[int, int, int]) -> None:
        pygame.draw.rect(surf, COL_HEADER, (0, 0, SCREEN_W, 34))
        pygame.draw.line(surf, COL_BORDER, (0, 34), (SCREEN_W, 34), 1)
        t_surf = self.f_ui_lg.render(title, True, COL_TEXT)
        surf.blit(t_surf, (12, 7))
        if right_badge:
            b_surf = self.f_ui_b.render(right_badge, True, (12, 16, 24))
            bw = b_surf.get_width() + 14
            bx = SCREEN_W - bw - 10
            pygame.draw.rect(surf, badge_col, (bx, 6, bw, 22), border_radius=5)
            surf.blit(b_surf, (bx + 7, 8))

    def _draw_footer(self, surf: pygame.Surface, top_status: str, controls_en: str) -> None:
        pygame.draw.rect(surf, COL_HEADER, (0, SCREEN_H - 46, SCREEN_W, 46))
        pygame.draw.line(surf, COL_BORDER, (0, SCREEN_H - 46), (SCREEN_W, SCREEN_H - 46), 1)
        s1 = self.f_ui_b.render(top_status[:78], True, COL_GOLD)
        s2 = self.f_ui_xs.render(controls_en, True, COL_MUTED)
        surf.blit(s1, (10, SCREEN_H - 42))
        surf.blit(s2, (10, SCREEN_H - 21))

    def _render_reader(self, surf: pygame.Surface) -> None:
        title = f"Koine Reader · {self.doc.title_en if self.doc else 'SBLGNT'}"
        mode_badge = "CHAR MODE (Y)" if self.char_mode else ("PICK WORDS (X)" if self.pick_mode else "WORD MODE (Y)")
        badge_col = COL_ORANGE if self.char_mode else (COL_TEAL if self.pick_mode else COL_GREEN)
        self._draw_top_bar(surf, title, mode_badge, badge_col)

        # Sub-bar showing English subtitle + L/R chapter hint
        pygame.draw.rect(surf, COL_SUBBAR, (0, 35, SCREEN_W, 24))
        sub = self.doc.subtitle_en if self.doc else ""
        surf.blit(self.f_ui_xs.render(sub, True, COL_MUTED), (12, 39))
        lr_txt = self.f_ui_xs.render("L/R: Prev/Next Chapter", True, COL_VERSE)
        surf.blit(lr_txt, (SCREEN_W - lr_txt.get_width() - 12, 39))

        # Layout verses & tokens in viewport (y=64 .. 430)
        view_top = 64
        view_h = SCREEN_H - 46 - view_top
        y_cursor = 0
        active_y = 0
        draw_ops: list[tuple[int, int, pygame.Surface, tuple[int, int, int, int] | None, tuple[int, int, int] | None]] = []

        if self.doc is not None:
            flat_i = 0
            for v in self.doc.verses:
                ref = str(v["ref"])
                toks = v["tokens"]
                assert isinstance(toks, list)
                x = 14
                ref_surf = self.f_ui_b.render(ref, True, COL_VERSE)
                draw_ops.append((x, y_cursor + 6, ref_surf, None, None))
                x += ref_surf.get_width() + 10

                for tok in toks:
                    w_surf = self.f_greek.render(tok.surface, True, COL_TEXT)
                    ww, wh = w_surf.get_size()
                    if x + ww > SCREEN_W - 14:
                        x = 28
                        y_cursor += 38

                    is_active = flat_i == self.cursor_idx
                    is_picked = flat_i in self.picked_indices
                    box_rect: tuple[int, int, int, int] | None = None
                    box_col: tuple[int, int, int] | None = None
                    if is_active:
                        active_y = y_cursor
                        box_rect = (x - 4, y_cursor + 1, ww + 8, wh + 4)
                        box_col = COL_GOLD
                    elif is_picked:
                        box_rect = (x - 3, y_cursor + 2, ww + 6, wh + 2)
                        box_col = COL_TEAL

                    draw_ops.append((x, y_cursor + 2, w_surf, box_rect, box_col))

                    # If active & CHAR mode, highlight the individual Greek letter
                    if is_active and self.char_mode and tok.word:
                        ci = max(0, min(len(tok.word) - 1, self.char_idx))
                        prefix_w = self.f_greek.size(tok.word[:ci])[0]
                        ch_w = max(8, self.f_greek.size(tok.word[ci])[0])
                        draw_ops.append(
                            (
                                x + prefix_w,
                                y_cursor + wh + 2,
                                pygame.Surface((0, 0)),
                                (x + prefix_w - 1, y_cursor + 2, ch_w + 2, wh + 2),
                                COL_ORANGE,
                            )
                        )

                    x += ww + 10
                    flat_i += 1
                y_cursor += 42

        # Keep active line smoothly centered inside viewport
        if active_y - self.scroll_y > view_h - 52:
            self.scroll_y = active_y - (view_h - 52)
        elif active_y - self.scroll_y < 12:
            self.scroll_y = max(0, active_y - 12)

        clip_prev = surf.get_clip()
        surf.set_clip(pygame.Rect(0, view_top, SCREEN_W, view_h))
        for dx, dy, s, brect, bcol in draw_ops:
            sy = view_top + dy - self.scroll_y
            if sy < view_top - 48 or sy > view_top + view_h + 10:
                continue
            if brect is not None and bcol is not None:
                rx, ry, rw, rh = brect
                ry_scr = view_top + ry - self.scroll_y
                pygame.draw.rect(surf, (38, 48, 70), (rx, ry_scr, rw, rh), border_radius=5)
                pygame.draw.rect(surf, bcol, (rx, ry_scr, rw, rh), width=2, border_radius=5)
            if s.get_width() > 0:
                surf.blit(s, (dx, sy))
        surf.set_clip(clip_prev)

        self._draw_footer(
            surf,
            self.status_msg,
            "A: English Lexicon · Start: Speak · Y: Word/Char · X: Pick · L/R: Chapter · Select: Menu",
        )

    def _render_lexicon_modal(self, surf: pygame.Surface) -> None:
        tok = self.active_token()
        if tok is None:
            return
        if self.char_mode:
            self._render_char_modal(surf, self.active_char())
            return

        lex = self.store.lookup_lemma(tok.lemma) or {}
        gloss = lex.get("gloss") or "—"
        citation = lex.get("full_citation") or tok.lemma
        danker = lex.get("danker_entry") or ""
        dodson = lex.get("dodson_entry") or ""
        strongs = lex.get("strongs") or ""
        morph = decode_morphgnt(tok.pos, tok.parse)
        pron = transliterate_koine(tok.word)
        diacritics = analyze_word_diacritics(tok.word)
        related = self.store.related_lexemes(tok.lemma, limit=4)

        self._draw_top_bar(surf, "English Lexicon, Grammar & Pronunciation", f"Verse {tok.verse}", COL_TEAL)

        body_top = 40
        body_h = SCREEN_H - 46 - body_top
        canvas = pygame.Surface((SCREEN_W - 20, 760))
        canvas.fill(COL_BG)
        cy = 6

        # Card 1: Greek Word, Lemma & English Gloss
        pygame.draw.rect(canvas, COL_CARD, (0, cy, 620, 96), border_radius=7)
        pygame.draw.rect(canvas, COL_GOLD, (0, cy, 620, 96), width=1, border_radius=7)
        w_head = self.f_greek_lg.render(f"{tok.word}   ·   {citation}", True, COL_TEXT)
        canvas.blit(w_head, (12, cy + 5))
        g_line = self.f_ui_lg.render(f"English Meaning: {gloss[:56]}", True, COL_GOLD)
        canvas.blit(g_line, (12, cy + 42))
        meta = f"Koine Sound: [{pron}]" + (f"   ·   Strong's G{strongs}" if strongs else "")
        canvas.blit(self.f_ui.render(meta, True, COL_TEAL), (12, cy + 68))
        cy += 106

        # Card 2: Plain-English Grammar Breakdown
        g_lines: list[str] = [f"Parse ({tok.pos} {tok.parse}): {morph.short_parse}"]
        for note in morph.english_notes:
            g_lines.extend(wrap_text(self.f_ui, f"• {note}", 594))
        card2_h = 34 + len(g_lines) * 20
        pygame.draw.rect(canvas, COL_CARD, (0, cy, 620, card2_h), border_radius=7)
        canvas.blit(self.f_ui_b.render("GRAMMATICAL ROLE IN THIS SENTENCE", True, COL_GREEN), (12, cy + 8))
        ty = cy + 30
        for ln in g_lines:
            canvas.blit(self.f_ui.render(ln, True, COL_TEXT), (12, ty))
            ty += 20
        cy += card2_h + 10

        # Card 3: Accents, Breathings & Diacritics on this Word
        d_lines: list[str] = []
        if diacritics:
            for d_name, kp, d_desc in diacritics:
                d_lines.extend(wrap_text(self.f_ui, f"• {d_name} [{kp}]: {d_desc}", 594))
        else:
            d_lines.append("• Unaccented proclitic/enclitic leaning into its neighboring word in cadence.")
        card3_h = 34 + len(d_lines) * 20
        pygame.draw.rect(canvas, COL_CARD, (0, cy, 620, card3_h), border_radius=7)
        canvas.blit(self.f_ui_b.render("BREATHING, ACCENT & CADENCE MARKS", True, COL_ORANGE), (12, cy + 8))
        ty = cy + 30
        for ln in d_lines:
            canvas.blit(self.f_ui.render(ln, True, COL_TEXT), (12, ty))
            ty += 20
        cy += card3_h + 10

        # Card 4: Lexica & Related Greek Family
        lex_lines: list[str] = []
        if danker:
            lex_lines.append(f"• Danker / BDAG Headword: {danker}")
        if dodson:
            lex_lines.append(f"• Dodson Entry: {dodson}")
        if related:
            rel_str = ", ".join(f"{r['lemma']} ('{r['gloss']}')" for r in related)
            lex_lines.extend(wrap_text(self.f_ui, f"• Related Greek Family: {rel_str}", 594))
        if not lex_lines:
            lex_lines.append(f"• Lemma: {tok.lemma}")
        card4_h = 34 + len(lex_lines) * 20
        pygame.draw.rect(canvas, COL_CARD, (0, cy, 620, card4_h), border_radius=7)
        canvas.blit(self.f_ui_b.render("LEXICON & RELATED GREEK WORDS", True, COL_VERSE), (12, cy + 8))
        ty = cy + 30
        for ln in lex_lines:
            canvas.blit(self.f_ui.render(ln, True, COL_TEXT), (12, ty))
            ty += 20
        cy += card4_h + 10

        max_scroll = max(0, cy - body_h)
        self.modal_scroll = min(self.modal_scroll, max_scroll)
        surf.blit(canvas, (10, body_top), area=pygame.Rect(0, self.modal_scroll, 620, body_h))

        self._draw_footer(
            surf,
            self.status_msg,
            "A/Start: Speak Koine · X: Hellenistic TTS · Y: Save to Study Feed · D-Pad: Scroll · B: Back",
        )

    def _render_char_modal(self, surf: pygame.Surface, ch: str) -> None:
        info = analyze_greek_char(ch)
        rec = self.lattice.lookup_glyph(str(info["glyph"]))
        self._draw_top_bar(surf, f"Character & Diacritic Study · {info['codepoint']}", "CHAR DETAIL", COL_ORANGE)

        y = 50
        pygame.draw.rect(surf, COL_CARD, (12, y, 616, 90), border_radius=8)
        surf.blit(self.f_greek_lg.render(str(info["glyph"]), True, COL_GOLD), (28, y + 14))
        surf.blit(
            self.f_ui_lg.render(f"Letter: {info['letter_name']}   ·   Sound: [{info['sound_cue']}]", True, COL_TEXT),
            (92, y + 14),
        )
        surf.blit(self.f_ui.render(str(info["sound_desc"]), True, COL_MUTED), (92, y + 46))
        if rec is not None:
            surf.blit(
                self.f_ui_xs.render(f"Ottentos Lattice: {rec.label} · cue \"{rec.cue}\"", True, COL_TEAL),
                (92, y + 68),
            )
        y += 104

        pygame.draw.rect(surf, COL_CARD, (12, y, 616, 260), border_radius=8)
        surf.blit(self.f_ui_b.render("DIACRITIC & KEYPAD COMPOSITION BREAKDOWN", True, COL_GREEN), (24, y + 10))
        ty = y + 36
        marks = info["marks"]
        assert isinstance(marks, list)
        if marks:
            for m_name, kp, m_desc in marks:
                for ln in wrap_text(self.f_ui, f"• {m_name} [{kp}]: {m_desc}", 588):
                    surf.blit(self.f_ui.render(ln, True, COL_TEXT), (24, ty))
                    ty += 22
        else:
            surf.blit(
                self.f_ui.render("• Bare Greek letter (no breathing, accent, or subscript attached).", True, COL_TEXT),
                (24, ty),
            )

        self._draw_footer(
            surf,
            self.status_msg,
            "A/Start: Speak Letter · Y: Save to Study Feed · B: Back to Reader",
        )

    def _render_study_feed(self, surf: pygame.Surface) -> None:
        self._draw_top_bar(
            surf,
            f"Study Feed & Accent Drills ({len(self.study_cards)} cards)",
            "STUDY FEED",
            COL_GREEN,
        )
        if not self.study_cards:
            surf.blit(self.f_ui_lg.render("No study cards yet.", True, COL_MUTED), (20, 80))
            return

        # Left list (width 220) + Right detail card (width 392)
        list_x, list_y, list_w = 10, 44, 224
        vis = 7
        start = max(0, min(self.study_idx - 3, max(0, len(self.study_cards) - vis)))
        for i, card in enumerate(self.study_cards[start : start + vis], start=start):
            ry = list_y + (i - start) * 52
            sel = i == self.study_idx
            pygame.draw.rect(surf, COL_CARD_HI if sel else COL_CARD, (list_x, ry, list_w, 48), border_radius=6)
            if sel:
                pygame.draw.rect(surf, COL_GOLD, (list_x, ry, list_w, 48), width=2, border_radius=6)
            surf.blit(self.f_ui_xs.render(card["kind"][:26], True, COL_TEAL), (list_x + 8, ry + 5))
            surf.blit(self.f_greek_sm.render(card["greek"][:18], True, COL_TEXT), (list_x + 8, ry + 21))

        active = self.study_cards[self.study_idx]
        dx, dy, dw, dh = 244, 44, 386, 380
        pygame.draw.rect(surf, COL_CARD, (dx, dy, dw, dh), border_radius=8)
        pygame.draw.rect(surf, COL_BORDER, (dx, dy, dw, dh), width=1, border_radius=8)
        surf.blit(self.f_ui_xs.render(active["kind"], True, COL_TEAL), (dx + 12, dy + 10))
        for idx_l, ln in enumerate(wrap_text(self.f_greek, active["greek"], dw - 24)[:2]):
            surf.blit(self.f_greek.render(ln, True, COL_GOLD), (dx + 12, dy + 30 + idx_l * 30))

        ty = dy + 98
        for ln in wrap_text(self.f_ui_b, active["title"], dw - 24):
            surf.blit(self.f_ui_b.render(ln, True, COL_TEXT), (dx + 12, ty))
            ty += 20
        ty += 6
        for ln in wrap_text(self.f_ui, active["cue"], dw - 24):
            surf.blit(self.f_ui.render(ln, True, COL_GREEN), (dx + 12, ty))
            ty += 20
        ty += 8
        for ln in wrap_text(self.f_ui, active["detail"], dw - 24):
            if ty > dy + dh - 24:
                break
            surf.blit(self.f_ui.render(ln, True, COL_MUTED), (dx + 12, ty))
            ty += 19

        self._draw_footer(
            surf,
            self.status_msg,
            "D-Pad Up/Down: Select Card · A/Start: Speak Koine · X: Hellenistic TTS · B: Back",
        )

    def _render_lattice(self, surf: pygame.Surface) -> None:
        rec = self.lattice.current_record()
        glyph = rec.glyph if rec else self.lattice.current_base
        self._draw_top_bar(
            surf,
            f"3x3 Breath x Cadence Lattice & Lexicon Search",
            f"Active: {glyph}",
            COL_ORANGE,
        )

        # Base vowel strip (L/R shoulder)
        bx = 12
        surf.blit(self.f_ui_xs.render("Vowel (L/R):", True, COL_MUTED), (bx, 46))
        bx += 82
        for b in ("α", "ε", "η", "ι", "ο", "υ", "ω", "ρ"):
            is_cur = b == self.lattice.current_base
            pygame.draw.rect(surf, COL_GOLD if is_cur else COL_CARD, (bx, 40, 34, 28), border_radius=5)
            col = (15, 20, 30) if is_cur else COL_TEXT
            surf.blit(self.f_greek_sm.render(b, True, col), (bx + 10, 41))
            bx += 40
        sub_col = COL_TEAL if self.lattice.iota_sub else COL_CARD
        pygame.draw.rect(surf, sub_col, (420, 40, 208, 28), border_radius=5)
        surf.blit(
            self.f_ui_xs.render(
                f"Y: Iota Subscript (KP_2) = {'ON' if self.lattice.iota_sub else 'OFF'}",
                True,
                (15, 20, 30) if self.lattice.iota_sub else COL_TEXT,
            ),
            (428, 46),
        )

        # Left: 3x3 Grid (Smooth /, Rough *, Diaeresis 5  x  Grave 4, Circumflex 8, Acute 6)
        gx, gy = 12, 78
        col_headers = ["Smooth (/)", "Rough (*)", "Diaer. (5)"]
        row_headers = ["Grv (4)", "Cir (8)", "Acu (6)"]
        for ci, ch_lbl in enumerate(col_headers):
            surf.blit(self.f_ui_xs.render(ch_lbl, True, COL_MUTED), (gx + 60 + ci * 74, gy))
        grid = self.lattice.grid_3x3()
        for ri, cad in enumerate(CADENCES_3X3):
            ry = gy + 20 + ri * 58
            surf.blit(self.f_ui_xs.render(row_headers[ri], True, COL_MUTED), (gx, ry + 18))
            for ci, ons in enumerate(ONSETS_3X3):
                cx = gx + 58 + ci * 74
                cell_rec = grid[(cad, ons)]
                sel = ri == self.lattice.grid_row and ci == self.lattice.grid_col
                pygame.draw.rect(
                    surf,
                    COL_CARD_HI if sel else COL_CARD,
                    (cx, ry, 68, 52),
                    border_radius=6,
                )
                pygame.draw.rect(
                    surf,
                    COL_GOLD if sel else COL_BORDER,
                    (cx, ry, 68, 52),
                    width=2 if sel else 1,
                    border_radius=6,
                )
                if cell_rec is not None:
                    gs = self.f_greek_lg.render(cell_rec.glyph, True, COL_TEXT)
                    surf.blit(gs, (cx + (68 - gs.get_width()) // 2, ry + 8))
                else:
                    surf.blit(self.f_ui_xs.render("—", True, COL_MUTED), (cx + 29, ry + 18))

        # Candidate strip below 3x3 grid
        cands = self.lattice.legal_candidates()
        strip = " · ".join(f"[{c.glyph}]" if rec and c.glyph == rec.glyph else c.glyph for c in cands[:10])
        surf.blit(self.f_greek_sm.render(strip, True, COL_TEAL), (12, 280))

        # Query box + Live 5,466-Lemma Search Results on the right
        rx, ry, rw = 296, 78, 332
        pygame.draw.rect(surf, COL_CARD, (rx, ry, rw, 36), border_radius=6)
        q_disp = self.lattice.query_buffer or f"({glyph})"
        surf.blit(self.f_ui_b.render(f"Search: {q_disp}", True, COL_GOLD), (rx + 10, ry + 9))

        ly = ry + 44
        for row in self.lattice_results[:6]:
            pygame.draw.rect(surf, COL_CARD, (rx, ly, rw, 46), border_radius=5)
            surf.blit(self.f_greek_sm.render(row["lemma"], True, COL_TEXT), (rx + 8, ly + 3))
            surf.blit(self.f_ui_xs.render(row["gloss"][:38], True, COL_GREEN), (rx + 8, ly + 26))
            ly += 50

        self._draw_footer(
            surf,
            self.lattice.status_note,
            "D-Pad: 3x3 Grid · L/R: Vowel · Y: Iota Sub · A: Append · B: Backspace/Exit · Start: Speak",
        )

    def _render_passages(self, surf: pygame.Surface) -> None:
        self._draw_top_bar(surf, "Choose Koine Greek Passage (SBLGNT)", f"{len(self.passages)} Chapters", COL_VERSE)
        vis = 8
        start = max(0, min(self.passage_pick_idx - 3, max(0, len(self.passages) - vis)))
        for i, (_, title_en, sub_en) in enumerate(self.passages[start : start + vis], start=start):
            ry = 44 + (i - start) * 46
            sel = i == self.passage_pick_idx
            pygame.draw.rect(surf, COL_CARD_HI if sel else COL_CARD, (14, ry, 612, 42), border_radius=6)
            if sel:
                pygame.draw.rect(surf, COL_GOLD, (14, ry, 612, 42), width=2, border_radius=6)
            surf.blit(self.f_ui_b.render(title_en, True, COL_GOLD if sel else COL_TEXT), (26, ry + 5))
            surf.blit(self.f_ui.render(sub_en, True, COL_MUTED), (26, ry + 22))

        self._draw_footer(surf, "Select a chapter to read", "D-Pad Up/Down: Choose · A: Open Chapter · B: Cancel")

    def _render_quick_menu(self, surf: pygame.Surface) -> None:
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((8, 11, 18, 195))
        surf.blit(overlay, (0, 0))

        mx, my, mw, mh = 120, 62, 400, 344
        pygame.draw.rect(surf, COL_CARD, (mx, my, mw, mh), border_radius=10)
        pygame.draw.rect(surf, COL_GOLD, (mx, my, mw, mh), width=2, border_radius=10)
        surf.blit(self.f_ui_lg.render("Koine Reader Menu (English)", True, COL_GOLD), (mx + 20, my + 14))

        items = [
            "1. Resume Reading",
            "2. Choose Greek Chapter (John / 1 John / Matt / Mark)",
            "3. Study Feed & Accent Drills",
            "4. 3x3 Breath x Cadence Lattice & Dictionary Search",
            "5. Sync Remote Bundle (HTTPS)",
            "6. Exit to App Launcher",
        ]
        for idx, label in enumerate(items):
            iy = my + 52 + idx * 45
            sel = idx == self.menu_idx
            pygame.draw.rect(surf, COL_CARD_HI if sel else COL_BG, (mx + 16, iy, mw - 32, 38), border_radius=6)
            if sel:
                pygame.draw.rect(surf, COL_TEAL, (mx + 16, iy, mw - 32, 38), width=2, border_radius=6)
            surf.blit(self.f_ui_b.render(label, True, COL_TEXT), (mx + 28, iy + 10))


def run_selfcheck(out_png: Path, store: ReaderStore, view: str, cursor_idx: int | None = None) -> int:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.display.init()
    pygame.font.init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    app = KoineReaderApp(store, initial_view=view)
    if cursor_idx is not None and app.flat_tokens:
        app._load_passage_by_index(0)
        app.cursor_idx = max(0, min(len(app.flat_tokens) - 1, cursor_idx))
        app._update_reader_status()
        app.view = view
    if view == "lattice":
        app.lattice.base_idx = 2  # eta (η)
        app.lattice.grid_row = 2  # Acute (6)
        app.lattice.grid_col = 1  # Rough (*)
        app.lattice.apply_kp_token("KP_Multiply")
        app.lattice.apply_kp_token("KP_6")  # ἥ
        app._refresh_lattice_search()
    app.render(screen)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(screen, str(out_png))
    pygame.quit()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Koine Greek Reader for GPi Case 2W")
    ap.add_argument(
        "--mode",
        choices=("reader", "lexicon", "study", "lattice", "passages"),
        default="reader",
    )
    ap.add_argument("--cursor", type=int, default=None, help="Initial token index for selfcheck")
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--selfcheck", type=Path, default=None, help="Render headless 640x480 PNG and exit")
    args = ap.parse_args(argv)

    store = ReaderStore(args.data_dir)
    if args.selfcheck is not None:
        return run_selfcheck(args.selfcheck, store, args.mode, args.cursor)

    pygame.init()
    pygame.joystick.init()
    for i in range(pygame.joystick.get_count()):
        pygame.joystick.Joystick(i).init()
    pygame.mouse.set_visible(False)

    flags = pygame.FULLSCREEN if os.environ.get("DISPLAY") else 0
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)
    pygame.display.set_caption("Koine Greek Reader")
    pygame.key.set_repeat(320, 65)

    app = KoineReaderApp(store, initial_view=args.mode)
    if args.mode == "lattice":
        app._refresh_lattice_search()

    clock = pygame.time.Clock()
    hat_state = (0, 0)
    hat_next_repeat_ms = 0
    dirty = True
    running = True

    KEY_TO_BTN = {
        pygame.K_RETURN: BTN_A,
        pygame.K_SPACE: BTN_START,
        pygame.K_ESCAPE: BTN_B,
        pygame.K_BACKSPACE: BTN_B,
        pygame.K_F2: BTN_Y,
        pygame.K_y: BTN_Y,
        pygame.K_F3: BTN_X,
        pygame.K_x: BTN_X,
        pygame.K_PAGEUP: BTN_L,
        pygame.K_LEFTBRACKET: BTN_L,
        pygame.K_PAGEDOWN: BTN_R,
        pygame.K_RIGHTBRACKET: BTN_R,
        pygame.K_TAB: BTN_SELECT,
        pygame.K_F1: BTN_SELECT,
    }
    KP_KEY_MAP = {
        pygame.K_KP4: "KP_4",
        pygame.K_KP8: "KP_8",
        pygame.K_KP6: "KP_6",
        pygame.K_KP2: "KP_2",
        pygame.K_KP5: "KP_5",
        pygame.K_KP_DIVIDE: "KP_Divide",
        pygame.K_KP_MULTIPLY: "KP_Multiply",
        pygame.K_KP_MINUS: "KP_Subtract",
    }

    while running:
        now_ms = pygame.time.get_ticks()
        if pygame.joystick.get_count() > 0 and pygame.joystick.Joystick(0).get_numhats() > 0:
            hx, hy = pygame.joystick.Joystick(0).get_hat(0)
            # SDL2 hat: hy=+1 is UP, hy=-1 is DOWN -> convert to screen dy (-1 up, +1 down)
            cur_hat = (hx, -hy)
            if cur_hat != (0, 0):
                if cur_hat != hat_state:
                    app.handle_direction(cur_hat[0], cur_hat[1])
                    hat_next_repeat_ms = now_ms + 300
                    dirty = True
                elif now_ms >= hat_next_repeat_ms:
                    app.handle_direction(cur_hat[0], cur_hat[1])
                    hat_next_repeat_ms = now_ms + 95
                    dirty = True
            hat_state = cur_hat

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                app.save_progress()
                app.audio.stop()
                running = False
                break
            if ev.type == pygame.JOYDEVICEADDED:
                pygame.joystick.Joystick(ev.device_index).init()
                dirty = True
            elif ev.type == pygame.JOYBUTTONDOWN:
                dirty = True
                if not app.handle_button(ev.button):
                    running = False
                    break
            elif ev.type == pygame.KEYDOWN:
                dirty = True
                if ev.key in KP_KEY_MAP and app.view == "lattice":
                    app.lattice.apply_kp_token(KP_KEY_MAP[ev.key])
                    app._refresh_lattice_search()
                elif ev.key == pygame.K_KP_ENTER and app.view == "lattice":
                    app.lattice.commit_to_query()
                    app._refresh_lattice_search()
                elif ev.key == pygame.K_UP:
                    app.handle_direction(0, -1)
                elif ev.key == pygame.K_DOWN:
                    app.handle_direction(0, 1)
                elif ev.key == pygame.K_LEFT:
                    app.handle_direction(-1, 0)
                elif ev.key == pygame.K_RIGHT:
                    app.handle_direction(1, 0)
                elif ev.key == pygame.K_q and (ev.mod & pygame.KMOD_CTRL):
                    app.save_progress()
                    app.audio.stop()
                    running = False
                    break
                elif ev.key in KEY_TO_BTN:
                    if not app.handle_button(KEY_TO_BTN[ev.key]):
                        running = False
                        break
            elif ev.type == pygame.VIDEOEXPOSE:
                dirty = True

        if dirty:
            app.render(screen)
            pygame.display.flip()
            dirty = False
        clock.tick(30)

    pygame.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

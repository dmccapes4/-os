#!/usr/bin/env python3
"""Ottentos Pygame Polytonic Editor v0.2 — Breath × Cadence + Audio/Lexicon Study Feed."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

from audio_and_llm import synthesize_ttl
from buffer import TextBuffer
from keypad_tokens import (
    is_keypad_scancode,
    is_multi_key,
    load_gr_simple_keymap,
    resolve_keypad_token,
)
from state_machine import OttentosStateMachine
from study_store import StudyEntry, StudyStore
from ui_renderer import EditorUI
from validator import MatrixValidator


def commit_active_if_any(sm: OttentosStateMachine, buf: TextBuffer, store: StudyStore | None = None) -> None:
    glyph = sm.commit_and_clear()
    if glyph is not None:
        completed = buf.insert_text(glyph, smart_sigma=sm.smart_sigma)
        if store is not None and store.auto_play_ttl_on_word:
            for w in completed:
                store.submit_ttl_breakdown(w, unit_kind="word", play_immediately=True, source_note="Typed word")


def copy_to_clipboard(text: str, ui: EditorUI, label: str = "") -> None:
    if not text:
        ui.set_flash("Nothing to copy")
        return
    copied = False
    try:
        pygame.scrap.put_text(text)
        copied = True
    except Exception:
        pass

    # Mirror to system X11/Wayland clipboard helpers only when their display server is active
    mirror_cmds: list[list[str]] = []
    if os.environ.get("WAYLAND_DISPLAY"):
        mirror_cmds.append(["wl-copy"])
    if os.environ.get("DISPLAY"):
        mirror_cmds.extend(
            [
                ["xclip", "-selection", "clipboard"],
                ["xsel", "--clipboard", "--input"],
            ]
        )
    for cmd in mirror_cmds:
        if shutil.which(cmd[0]):
            try:
                res = subprocess.run(
                    cmd,
                    input=text.encode("utf-8"),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=1.5,
                    check=False,
                )
                if res.returncode == 0:
                    copied = True
                    break
            except Exception:
                pass

    preview = text.replace("\n", " ⏎ ")
    if len(preview) > 38:
        preview = preview[:37] + "…"
    prefix = f"{label}: " if label else ""
    if copied:
        ui.set_flash(f"Copied {prefix}«{preview}» ({len(text)} chars)")
    else:
        ui.set_flash(f"Clipboard unavailable for «{preview}»")


def paste_from_clipboard(buf: TextBuffer, smart_sigma: bool) -> None:
    try:
        if pygame.scrap.has_text():
            txt = pygame.scrap.get_text()
            if txt:
                buf.insert_text(txt, smart_sigma=smart_sigma)
                return
    except pygame.error:
        pass
    if shutil.which("xclip"):
        try:
            out = subprocess.check_output(["xclip", "-selection", "clipboard", "-o"], timeout=1.5)
            if out:
                buf.insert_text(out.decode("utf-8", errors="replace"), smart_sigma=smart_sigma)
        except Exception:
            pass


def _selected_target_for_narration(sm: OttentosStateMachine, buf: TextBuffer) -> tuple[str, str]:
    """Return `(unit_kind, target_text)` from active compose cell or cursor selection."""
    if sm.active is not None:
        g = sm.current_glyph()
        commit_active_if_any(sm, buf)
        return ("char", g)
    ukind, utext, _ = buf.selected_unit()
    return (ukind, utext)


def _play_entry_best_audio(ent: StudyEntry, store: StudyStore, ui: EditorUI) -> None:
    el = ent.resolve_audio_path("eleven_wav")
    if el is not None:
        store.player.play(el)
        ui.set_flash(f"▶ Playing ElevenLabs: {ent.greek}")
        return
    ttl = ent.resolve_audio_path("ttl_wav")
    if ttl is not None:
        store.player.play(ttl)
        ui.set_flash(f"▶ Playing TTL (eSpeak): {ent.greek}")
        return
    mic = ent.resolve_audio_path("mic_wav")
    if mic is not None:
        store.player.play(mic)
        ui.set_flash("▶ Playing Microphone Recording")
        return
    # Synthesize fast local TTL fallback immediately
    head = ent.greek.split(" ")[0].strip("()·") or ent.greek
    w = synthesize_ttl(head, greek_surface=head)
    if w is not None:
        store.player.play(w)
        ui.set_flash(f"▶ Playing synthesized TTL: {head}")


def run_headless_selfcheck(out_png: Path, open_modal_id: str | None = None) -> None:
    """Render populated demonstration frame(s) to PNG for automated visual verification."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.display.init()
    pygame.font.init()
    surf = pygame.display.set_mode((1340, 820))
    validator = MatrixValidator()
    sm = OttentosStateMachine(validator)
    buf = TextBuffer()
    store = StudyStore(validator)
    ui = EditorUI(validator)

    buf.insert_text("Ἐν ἀρχῇ ἦν ὁ λόγος, καὶ ὁ λόγος ἦν πρὸς τὸν θεόν,\n", smart_sigma=True)
    buf.insert_text("καὶ θεὸς ἦν ὁ λόγος. οὗτος ἦν ἐν ἀρχῇ πρὸς τὸν θεόν.\n", smart_sigma=True)
    buf.insert_text("πάντα δι' αὐτοῦ ἐγένετο, καὶ χωρὶς αὐτοῦ ἐγένετο οὐδὲ ἕν.", smart_sigma=True)

    # Show WORD cursor navigation + picked-word badges
    buf.set_nav_mode("word")
    buf.row = 0
    buf.col = 13  # selects λόγος on line 1
    buf.start_series_copy()
    buf.handle_word_click_for_copy(0, 14)  # [1] λόγος
    buf.handle_word_click_for_copy(1, 4)   # [2] θεὸς
    buf.handle_word_click_for_copy(2, 10)  # [3] αὐτοῦ
    ui.last_raw_key_desc = "<Right> [WORD mode · 2x tap edge wraps]"

    if open_modal_id:
        ui.open_modal(open_modal_id)

    ui.render(surf, buf, sm, store, numlock_on=True, mouse_pos=(0, 0))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surf, str(out_png))
    pygame.quit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ottentos Pygame Polytonic Editor")
    parser.add_argument("file", nargs="?", help="Optional .gk / .txt UTF-8 file to open")
    parser.add_argument("--headless-selfcheck", type=Path, help="Render self-check screenshot PNG and exit")
    parser.add_argument("--headless-modal-id", type=str, default=None, help="Optional entry ID to open in modal during selfcheck")
    args = parser.parse_args(argv)

    if args.headless_selfcheck is not None:
        run_headless_selfcheck(args.headless_selfcheck, open_modal_id=args.headless_modal_id)
        return 0

    pygame.display.init()
    pygame.font.init()
    pygame.display.set_caption("Ottentos Polytonic Editor · gr+simple · Breath × Cadence · Study Feed")
    screen = pygame.display.set_mode((1340, 820), pygame.RESIZABLE)
    pygame.key.set_repeat(380, 38)

    validator = MatrixValidator()
    sm = OttentosStateMachine(validator)
    store = StudyStore(validator)
    keymap = load_gr_simple_keymap()
    default_path = (
        Path(args.file).expanduser().resolve()
        if args.file
        else Path(__file__).resolve().parent.parent / "notes" / "scratch.gk"
    )
    buf = TextBuffer(default_path if args.file else None)
    buf.filepath = default_path
    ui = EditorUI(validator)

    clock = pygame.time.Clock()
    suppress_next_textinput: bool = False
    held_horiz_arrow_key: int | None = None
    running = True

    while running:
        # Drain async worker notifications
        while True:
            try:
                kind, msg = store.ui_events.get_nowait()
                if kind == "flash":
                    ui.set_flash(msg)
            except Exception:
                break

        numlock_on = bool(pygame.key.get_mods() & pygame.KMOD_NUM)
        sm.sync_numlock(numlock_on)
        mouse_pos = pygame.mouse.get_pos()
        win_w, win_h = screen.get_size()

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                store.player.stop()
                if store.recorder.is_recording:
                    store.recorder.stop()
                commit_active_if_any(sm, buf)
                running = False
                break

            if ev.type == pygame.KEYUP:
                if ev.key in (pygame.K_LEFT, pygame.K_RIGHT) and held_horiz_arrow_key == ev.key:
                    held_horiz_arrow_key = None
                continue

            if ev.type == pygame.VIDEORESIZE:
                screen = pygame.display.set_mode((max(760, ev.w), max(480, ev.h)), pygame.RESIZABLE)
                continue

            if ev.type == pygame.MOUSEWHEEL:
                if ui.modal_entry_id is not None:
                    ui.modal_scroll_px = max(0, min(ui.modal_max_scroll_px, ui.modal_scroll_px - ev.y * 42))
                elif ui.show_right_panel and mouse_pos[0] >= ui.editor_width(win_w):
                    ui.feed_scroll_px = max(0, min(ui.feed_max_scroll_px, ui.feed_scroll_px - ev.y * 42))
                else:
                    buf.scroll_row = max(0, min(max(0, len(buf.lines) - 1), buf.scroll_row - ev.y * 3))
                continue

            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                # 1. Modal intercepts clicks when open
                if ui.modal_entry_id is not None:
                    mz = ui.hit_test_modal(ev.pos)
                    if mz is not None:
                        _dispatch_modal_action(mz.action_id, mz.payload, sm, buf, store, ui)
                    continue

                # 2. Top Toolbar
                tz = ui.hit_test_toolbar(ev.pos)
                if tz is not None:
                    ui.search_focused = False
                    _dispatch_toolbar_action(tz.action_id, sm, buf, store, ui)
                    continue

                # 3. Right Panel (Tabs, Search Bar, Cards)
                pz = ui.hit_test_right_panel(ev.pos)
                if pz is not None:
                    _dispatch_panel_action(pz.action_id, pz.payload, store, ui)
                    continue

                # 4. Main Editor Canvas
                target = ui.pixel_to_caret(ev.pos, buf, win_w, win_h)
                if target is not None:
                    ui.search_focused = False
                    commit_active_if_any(sm, buf, store)
                    buf.finalize_sigma_at_caret(sm.smart_sigma)
                    r_click, c_click = target
                    if buf.copy_mode in ("section", "series"):
                        status, payload = buf.handle_word_click_for_copy(r_click, c_click)
                        if status == "section_copied":
                            copy_to_clipboard(payload, ui, label="section")
                        else:
                            ui.set_flash(payload)
                    else:
                        buf.row, buf.col = r_click, c_click
                        buf._clear_edge_latch()
                        if buf.nav_mode == "word":
                            w = buf.word_at(r_click, c_click, snap_nearest=True)
                            if w is not None:
                                buf.col = w.start_col
                continue

            if ev.type == pygame.KEYDOWN:
                suppress_next_textinput = False
                ev_numlock = bool(ev.mod & pygame.KMOD_NUM)
                ctrl = bool(ev.mod & pygame.KMOD_CTRL) and ev.scancode != pygame.KSCAN_RCTRL
                alt_or_gui = bool(ev.mod & (pygame.KMOD_ALT | pygame.KMOD_GUI))
                shift = bool(ev.mod & pygame.KMOD_SHIFT)

                # Modal keyboard navigation when open
                if ui.modal_entry_id is not None:
                    suppress_next_textinput = True
                    if ev.key == pygame.K_ESCAPE:
                        ui.close_modal()
                    elif ev.key == pygame.K_DOWN:
                        ui.modal_scroll_px = min(ui.modal_max_scroll_px, ui.modal_scroll_px + 36)
                    elif ev.key == pygame.K_UP:
                        ui.modal_scroll_px = max(0, ui.modal_scroll_px - 36)
                    elif ev.key == pygame.K_SPACE:
                        ent = store.get_entry(ui.modal_entry_id)
                        if ent is not None:
                            _play_entry_best_audio(ent, store, ui)
                    continue

                # Fuzzy Search Bar keyboard input when focused
                if ui.search_focused and not ctrl:
                    if ev.key == pygame.K_ESCAPE:
                        ui.search_focused = False
                        suppress_next_textinput = True
                        continue
                    if ev.key == pygame.K_BACKSPACE:
                        ui.search_query = ui.search_query[:-1]
                        ui.feed_scroll_px = 0
                        suppress_next_textinput = True
                        continue
                    if ev.key == pygame.K_RETURN:
                        hits = store.search(ui.search_query)
                        if hits:
                            ui.open_modal(hits[0].id)
                        suppress_next_textinput = True
                        continue

                # 1. MULTI_KEY (Right Ctrl via compose:rctrl)
                if is_multi_key(ev.scancode, ev.key):
                    sm.handle_multi_key()
                    ui.last_raw_key_desc = f"<MULTI_KEY> (scan={ev.scancode})"
                    suppress_next_textinput = True
                    continue

                # 2. Ottentos Numpad Router (scancodes 83..99)
                if is_keypad_scancode(ev.scancode):
                    token = resolve_keypad_token(ev.scancode, ev_numlock)
                    ui.last_raw_key_desc = f"<{token}> (scan={ev.scancode}, KMOD_NUM={int(ev_numlock)})"
                    if token == "KP_Enter" and buf.copy_mode == "series":
                        suppress_next_textinput = True
                        joined = buf.finish_series_copy()
                        if joined:
                            copy_to_clipboard(joined, ui, label="word series")
                        else:
                            ui.set_flash("Word series copy cancelled (0 words selected)")
                        continue
                    if token is not None and (sm.compose_armed or token == "Num_Lock") and not ui.search_focused:
                        suppress_next_textinput = True
                        action, payload = sm.handle_keypad_token(token, ev_numlock)
                        if action == "commit" and payload is not None:
                            completed = buf.insert_text(payload, smart_sigma=sm.smart_sigma)
                            if store.auto_play_ttl_on_word:
                                for w in completed:
                                    store.submit_ttl_breakdown(w, unit_kind="word", play_immediately=True)
                        elif action == "passthrough_enter":
                            completed = buf.insert_text("\n", smart_sigma=sm.smart_sigma)
                            if store.auto_play_ttl_on_word:
                                for w in completed:
                                    store.submit_ttl_breakdown(w, unit_kind="word", play_immediately=True)
                        continue

                # 3. Ctrl shortcuts & Function Keys
                if ctrl:
                    suppress_next_textinput = True
                    if ev.key == pygame.K_s:
                        commit_active_if_any(sm, buf, store)
                        saved = buf.save()
                        ui.set_flash(f"Saved {saved}")
                    elif ev.key == pygame.K_n:
                        commit_active_if_any(sm, buf, store)
                        buf.new_document()
                        ui.set_flash("New scratch buffer")
                    elif ev.key == pygame.K_c:
                        commit_active_if_any(sm, buf, store)
                        copy_to_clipboard(buf.full_text(), ui, label="entire text")
                    elif ev.key == pygame.K_v:
                        commit_active_if_any(sm, buf, store)
                        paste_from_clipboard(buf, sm.smart_sigma)
                    elif ev.key == pygame.K_f:
                        ui.show_right_panel = True
                        ui.right_tab = "feed"
                        ui.search_focused = True
                        ui.set_flash("Fuzzy search focused (Esc returns to editor)")
                    elif ev.key == pygame.K_z:
                        if sm.active is not None:
                            sm.handle_keypad_token("KP_Subtract", ev_numlock)
                        else:
                            buf.undo()
                    elif ev.key in (pygame.K_EQUALS, pygame.K_PLUS):
                        ui.adjust_font_size(2)
                    elif ev.key == pygame.K_MINUS:
                        ui.adjust_font_size(-2)
                    elif ev.key == pygame.K_q:
                        commit_active_if_any(sm, buf)
                        running = False
                    continue

                if ev.key == pygame.K_F2:
                    commit_active_if_any(sm, buf, store)
                    mode = buf.toggle_nav_mode()
                    ui.set_flash(f"Arrow cursor browse mode: {mode.upper()}")
                    continue
                if ev.key == pygame.K_F3:
                    ui.show_right_panel = True
                    ui.right_tab = "hud" if ui.right_tab == "feed" else "feed"
                    continue
                if ev.key == pygame.K_F4:
                    commit_active_if_any(sm, buf, store)
                    ui.greek_mode = not ui.greek_mode
                    continue
                if ev.key == pygame.K_F6:
                    _dispatch_toolbar_action("toggle_mic", sm, buf, store, ui)
                    continue
                if ev.key == pygame.K_F7:
                    _dispatch_toolbar_action("speak_ttl", sm, buf, store, ui)
                    continue
                if ev.key == pygame.K_F8:
                    _dispatch_toolbar_action("save_eleven", sm, buf, store, ui)
                    continue
                if ev.key == pygame.K_F9:
                    _dispatch_toolbar_action("copy_section", sm, buf, store, ui)
                    continue
                if ev.key == pygame.K_F10:
                    _dispatch_toolbar_action("copy_series", sm, buf, store, ui)
                    continue

                if ui.search_focused:
                    # Let gr+simple or ASCII feed into search_query
                    if ui.greek_mode and not alt_or_gui and ev.scancode in keymap:
                        suppress_next_textinput = True
                        m = keymap[ev.scancode]
                        ui.search_query += m.shifted if shift else m.unshifted
                        ui.feed_scroll_px = 0
                    continue

                # 4. Main-board Escape, Enter, Editing, & Arrow Navigation
                if ev.key == pygame.K_ESCAPE:
                    if buf.copy_mode is not None:
                        buf.cancel_copy_mode()
                        ui.set_flash("Cancelled selection copy mode")
                    elif sm.active is not None:
                        cur = sm.current_record()
                        if cur is not None and cur.series != "bare":
                            sm.active.committed_layers.clear()
                            sm.active.working_layer = None
                            sm.active.preview_override = None
                            sm.last_status_note = f"Cleared marks on {sm.active.base}"
                        else:
                            commit_active_if_any(sm, buf, store)
                    continue

                if ev.key == pygame.K_RETURN:
                    suppress_next_textinput = True
                    commit_active_if_any(sm, buf, store)
                    # If in Pick Word Series mode, Enter copies the picked series!
                    if buf.copy_mode == "series":
                        joined = buf.finish_series_copy()
                        if joined:
                            copy_to_clipboard(joined, ui, label="word series")
                        else:
                            ui.set_flash("Word series copy cancelled (0 words selected)")
                        continue
                    completed = buf.insert_text("\n", smart_sigma=sm.smart_sigma)
                    if store.auto_play_ttl_on_word:
                        for w in completed:
                            store.submit_ttl_breakdown(w, unit_kind="word", play_immediately=True)
                    continue

                if ev.key == pygame.K_BACKSPACE:
                    suppress_next_textinput = True
                    if buf.copy_mode == "series":
                        if buf.picked_words:
                            removed = buf.picked_words.pop()
                            ui.set_flash(f"Unpicked «{removed.text}» ({len(buf.picked_words)} remaining)")
                        else:
                            ui.set_flash("0 words picked (Esc exits Pick Words mode)")
                        continue
                    if buf.copy_mode == "section":
                        buf.section_start = None
                        ui.set_flash("Cleared section start — click START word (Esc exits)")
                        continue
                    if sm.active is not None:
                        sm.active = None
                        sm.last_status_note = "Deleted active vowel"
                    else:
                        buf.backspace()
                    continue

                if ev.key == pygame.K_SPACE and buf.copy_mode in ("section", "series"):
                    suppress_next_textinput = True
                    status, payload = buf.handle_word_click_for_copy(buf.row, buf.col)
                    if status == "section_copied":
                        copy_to_clipboard(payload, ui, label="section")
                    else:
                        ui.set_flash(payload)
                    continue

                if ev.key == pygame.K_DELETE:
                    commit_active_if_any(sm, buf, store)
                    buf.delete_forward()
                    suppress_next_textinput = True
                    continue

                if ev.key == pygame.K_TAB:
                    commit_active_if_any(sm, buf, store)
                    buf.insert_text("    ", smart_sigma=sm.smart_sigma)
                    suppress_next_textinput = True
                    continue

                if ev.key in (
                    pygame.K_LEFT,
                    pygame.K_RIGHT,
                    pygame.K_UP,
                    pygame.K_DOWN,
                    pygame.K_HOME,
                    pygame.K_END,
                ):
                    commit_active_if_any(sm, buf, store)
                    now_ms = pygame.time.get_ticks()
                    is_auto_repeat = held_horiz_arrow_key == ev.key

                    if ev.key == pygame.K_LEFT:
                        # Prevent continuous key-repeat hold from accidentally double-tap wrapping at line edge
                        at_left_edge = (buf.col == 0) or (
                            buf.nav_mode == "word"
                            and (not buf.words_on_line(buf.row) or buf.col <= buf.words_on_line(buf.row)[0].start_col)
                        )
                        if is_auto_repeat and at_left_edge:
                            continue
                        held_horiz_arrow_key = ev.key
                        note = buf.move_left(sm.smart_sigma, now_ms=now_ms)
                        if note:
                            ui.set_flash(note, 1600)
                        ui.last_raw_key_desc = f"<Left> [{buf.nav_mode.upper()}]"
                    elif ev.key == pygame.K_RIGHT:
                        at_right_edge = (buf.col >= len(buf.lines[buf.row])) or (
                            buf.nav_mode == "word"
                            and (not buf.words_on_line(buf.row) or buf.col >= buf.words_on_line(buf.row)[-1].start_col)
                        )
                        if is_auto_repeat and at_right_edge:
                            continue
                        held_horiz_arrow_key = ev.key
                        note = buf.move_right(sm.smart_sigma, now_ms=now_ms)
                        if note:
                            ui.set_flash(note, 1600)
                        ui.last_raw_key_desc = f"<Right> [{buf.nav_mode.upper()}]"
                    elif ev.key == pygame.K_UP:
                        buf.move_up(sm.smart_sigma)
                        ui.last_raw_key_desc = f"<Up> [{buf.nav_mode.upper()}]"
                    elif ev.key == pygame.K_DOWN:
                        buf.move_down(sm.smart_sigma)
                        ui.last_raw_key_desc = f"<Down> [{buf.nav_mode.upper()}]"
                    elif ev.key == pygame.K_HOME:
                        buf.move_home(sm.smart_sigma)
                    elif ev.key == pygame.K_END:
                        buf.move_end(sm.smart_sigma)
                    continue

                # Prevent accidental text edits while actively picking words or a section
                if buf.copy_mode in ("section", "series"):
                    suppress_next_textinput = True
                    ui.set_flash("Word selection active: Click words (or Arrows + Space), Enter to copy, Esc to exit")
                    continue

                # 5. Greek Simple (`gr+simple`) scancode mapper
                if ui.greek_mode and not alt_or_gui and ev.scancode in keymap:
                    suppress_next_textinput = True
                    mapping = keymap[ev.scancode]
                    ch = mapping.shifted if shift else mapping.unshifted
                    ui.last_raw_key_desc = f"gr+simple '{ch}' (scan={ev.scancode})"
                    commit_active_if_any(sm, buf, store)
                    buf.apply_smart_sigma_before_char(ch, sm.smart_sigma)
                    if sm.compose_armed and validator.is_composable_base(ch):
                        sm.begin_nucleus(ch, buf.line_prefix_before_caret(), ev_numlock)
                    else:
                        completed = buf.insert_text(ch, smart_sigma=sm.smart_sigma)
                        if store.auto_play_ttl_on_word:
                            for w in completed:
                                store.submit_ttl_breakdown(w, unit_kind="word", play_immediately=True)
                    continue

            if ev.type == pygame.TEXTINPUT:
                if suppress_next_textinput:
                    suppress_next_textinput = False
                    continue
                if not ev.text:
                    continue
                if ui.search_focused:
                    ui.search_query += ev.text
                    ui.feed_scroll_px = 0
                    continue
                if buf.copy_mode in ("section", "series"):
                    continue
                ui.last_raw_key_desc = f"TEXT '{ev.text}'"
                for ch in ev.text:
                    commit_active_if_any(sm, buf, store)
                    buf.apply_smart_sigma_before_char(ch, sm.smart_sigma)
                    if ui.greek_mode and sm.compose_armed and validator.is_composable_base(ch):
                        sm.begin_nucleus(ch, buf.line_prefix_before_caret(), numlock_on)
                    else:
                        completed = buf.insert_text(ch, smart_sigma=sm.smart_sigma if ui.greek_mode else False)
                        if store.auto_play_ttl_on_word:
                            for w in completed:
                                store.submit_ttl_breakdown(w, unit_kind="word", play_immediately=True)

        ui.render(screen, buf, sm, store, numlock_on, mouse_pos)
        pygame.display.flip()
        clock.tick(60)

    pygame.quit()
    return 0


def _dispatch_toolbar_action(
    act: str, sm: OttentosStateMachine, buf: TextBuffer, store: StudyStore, ui: EditorUI
) -> None:
    if act == "new":
        commit_active_if_any(sm, buf, store)
        buf.new_document()
        ui.set_flash("Cleared buffer")
    elif act == "save":
        commit_active_if_any(sm, buf, store)
        saved = buf.save()
        ui.set_flash(f"Saved {saved}")
    elif act == "copy_all":
        commit_active_if_any(sm, buf, store)
        copy_to_clipboard(buf.full_text(), ui, label="entire text")
    elif act == "copy_section":
        commit_active_if_any(sm, buf, store)
        if buf.copy_mode == "section":
            buf.cancel_copy_mode()
            ui.set_flash("Cancelled section copy")
        else:
            buf.start_section_copy()
            ui.set_flash("Click START word, then END word to copy whole section")
    elif act == "copy_series":
        commit_active_if_any(sm, buf, store)
        if buf.copy_mode == "series":
            joined = buf.finish_series_copy()
            if joined:
                copy_to_clipboard(joined, ui, label="word series")
            else:
                ui.set_flash("Cancelled word series selection")
        else:
            buf.start_series_copy()
            ui.set_flash("Click series of words in order, then press Enter to copy")
    elif act == "toggle_nav":
        commit_active_if_any(sm, buf, store)
        m = buf.toggle_nav_mode()
        ui.set_flash(f"Cursor browse mode: {m.upper()}")
    elif act == "toggle_compose":
        commit_active_if_any(sm, buf, store)
        sm.compose_armed = not sm.compose_armed
        sm.last_status_note = "Compose ARMED" if sm.compose_armed else "Compose IDLE"
    elif act == "numlock_info":
        ui.set_flash("Press physical Num_Lock key to switch Fluent (KP_1..9) <-> Preview (KP_Nav)")
    elif act == "toggle_lang":
        commit_active_if_any(sm, buf, store)
        ui.greek_mode = not ui.greek_mode
    elif act == "font_dec":
        ui.adjust_font_size(-2)
    elif act == "font_inc":
        ui.adjust_font_size(2)
    elif act == "toggle_theme":
        ui.toggle_theme()
    elif act == "sel_info":
        ukind, utext = _selected_target_for_narration(sm, buf)
        ui.set_flash(f"Selected {ukind}: «{utext or 'none'}» — press F7 for TTL or F8 for ElevenLabs+Logeion")
    elif act == "speak_ttl":
        ukind, utext = _selected_target_for_narration(sm, buf)
        if not utext:
            ui.set_flash("Place cursor on a Greek word or character first")
            return
        ui.show_right_panel = True
        ui.right_tab = "feed"
        ui.feed_scroll_px = 0
        store.submit_ttl_breakdown(utext, unit_kind=ukind, play_immediately=True, source_note=f"Selected {ukind}")
        ui.set_flash(f"Synthesizing TTL + phonetic breakdown for {ukind} «{utext}»…")
    elif act == "save_eleven":
        ukind, utext = _selected_target_for_narration(sm, buf)
        if not utext:
            ui.set_flash("Place cursor on a Greek word or character first")
            return
        ui.show_right_panel = True
        ui.right_tab = "feed"
        ui.feed_scroll_px = 0
        store.submit_elevenlabs_and_lexicon(utext, unit_kind=ukind, play_immediately=True)
        ui.set_flash(f"Querying ElevenLabs + Logeion + MorphGNT for {ukind} «{utext}»…")
    elif act == "toggle_mic":
        ui.show_right_panel = True
        ui.right_tab = "feed"
        ui.feed_scroll_px = 0
        _, msg = store.toggle_mic_capture()
        ui.set_flash(msg, 3500)
    elif act == "toggle_autottl":
        store.auto_play_ttl_on_word = not store.auto_play_ttl_on_word
        ui.set_flash(f"Auto-TTL on word completion: {'ON' if store.auto_play_ttl_on_word else 'OFF'}")
    elif act == "tab_feed":
        if ui.show_right_panel and ui.right_tab == "feed":
            ui.show_right_panel = False
        else:
            ui.show_right_panel = True
            ui.right_tab = "feed"
    elif act == "tab_hud":
        if ui.show_right_panel and ui.right_tab == "hud":
            ui.show_right_panel = False
        else:
            ui.show_right_panel = True
            ui.right_tab = "hud"


def _dispatch_panel_action(act: str, payload: str, store: StudyStore, ui: EditorUI) -> None:
    if act == "tab_feed":
        ui.right_tab = "feed"
    elif act == "tab_hud":
        ui.right_tab = "hud"
        ui.search_focused = False
    elif act == "focus_search":
        ui.search_focused = True
    elif act == "clear_search":
        ui.search_query = ""
        ui.feed_scroll_px = 0
        ui.search_focused = True
    elif act == "card_play":
        ent = store.get_entry(payload)
        if ent is not None:
            _play_entry_best_audio(ent, store, ui)
    elif act == "card_open":
        ui.search_focused = False
        ui.open_modal(payload)


def _dispatch_modal_action(
    act: str, payload: str, sm: OttentosStateMachine, buf: TextBuffer, store: StudyStore, ui: EditorUI
) -> None:
    if act == "modal_close":
        ui.close_modal()
        return
    ent = store.get_entry(payload) if payload else (store.get_entry(ui.modal_entry_id) if ui.modal_entry_id else None)
    if ent is None:
        return

    if act == "modal_play_eleven":
        p = ent.resolve_audio_path("eleven_wav")
        if p is not None:
            store.player.play(p)
            ui.set_flash(f"▶ Playing ElevenLabs: {ent.greek}")
        else:
            head = ent.greek.split(" ")[0].strip("()·") or ent.greek
            store.submit_elevenlabs_and_lexicon(head, unit_kind=ent.unit_kind, existing_entry_id=ent.id, play_immediately=True)
            ui.set_flash(f"Generating ElevenLabs + Logeion for «{head}»…")
    elif act == "modal_play_ttl":
        p = ent.resolve_audio_path("ttl_wav")
        if p is not None:
            store.player.play(p)
            ui.set_flash(f"▶ Playing TTL: {ent.greek}")
        else:
            head = ent.greek.split(" ")[0].strip("()·") or ent.greek
            w = synthesize_ttl(head, greek_surface=head)
            if w is not None:
                ent.ttl_wav = str(w.relative_to(Path(__file__).resolve().parent))
                store.upsert_entry(ent, bump_to_top=False)
                store.player.play(w)
                ui.set_flash(f"▶ Playing TTL: {head}")
    elif act == "modal_play_mic":
        p = ent.resolve_audio_path("mic_wav")
        if p is not None:
            store.player.play(p)
            ui.set_flash("▶ Playing Microphone Recording")
    elif act == "modal_stop_audio":
        store.player.stop()
        ui.set_flash("Stopped audio playback")
    elif act == "modal_fetch_lex":
        head = ent.greek.split(" ")[0].strip("()·") or ent.greek
        store.submit_elevenlabs_and_lexicon(head, unit_kind=ent.unit_kind, existing_entry_id=ent.id, play_immediately=True)
        ui.set_flash(f"Refreshing ElevenLabs + Logeion + MorphGNT for «{head}»…")
    elif act == "modal_copy_greek":
        copy_to_clipboard(ent.greek, ui, label="entry Greek")
    elif act == "modal_insert_greek":
        head = ent.greek.split(" ")[0].strip("()·") or ent.greek
        commit_active_if_any(sm, buf)
        buf.insert_text(head, smart_sigma=sm.smart_sigma)
        ui.close_modal()
        ui.set_flash(f"Inserted «{head}» at caret")


if __name__ == "__main__":
    sys.exit(main())

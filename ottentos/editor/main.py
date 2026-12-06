#!/usr/bin/env python3
"""Ottentos Pygame Polytonic Editor — standalone SDL2 editor implementing BREATH_CADENCE_MATRIX.md."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

from buffer import TextBuffer
from keypad_tokens import (
    is_keypad_scancode,
    is_multi_key,
    load_gr_simple_keymap,
    resolve_keypad_token,
)
from state_machine import OttentosStateMachine
from ui_renderer import EditorUI
from validator import MatrixValidator


def commit_active_if_any(sm: OttentosStateMachine, buf: TextBuffer) -> None:
    glyph = sm.commit_and_clear()
    if glyph is not None:
        buf.insert_text(glyph, smart_sigma=sm.smart_sigma)


def run_headless_selfcheck(out_png: Path) -> None:
    """Render a populated demonstration frame to PNG for automated visual verification."""
    import os

    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.display.init()
    pygame.font.init()
    surf = pygame.display.set_mode((1200, 760))
    validator = MatrixValidator()
    sm = OttentosStateMachine(validator)
    buf = TextBuffer()
    ui = EditorUI(validator)

    buf.insert_text("ἐν ἀρχῇ ἦν ὁ λόγος, καὶ ὁ λόγος ἦν πρὸς τὸν θεόν,\n", smart_sigma=True)
    buf.insert_text("καὶ θεὸς ἦν ὁ λόγος. οὗτος ἦν ἐν ἀρχῇ πρὸς τὸν θεόν.\n", smart_sigma=True)
    buf.insert_text("πάντα δι' αὐτοῦ ἐγένετο · ", smart_sigma=True)

    # Demonstrate active inverted cell in Preview + Combinatorial mode on eta (ἥ)
    sm.begin_nucleus("η", buf.line_prefix_before_caret(), numlock_on=False)
    sm.handle_keypad_token("KP_Multiply", numlock_on=False)
    sm.handle_keypad_token("KP_Insert", numlock_on=False)
    sm.handle_keypad_token("KP_Right", numlock_on=False)
    ui.last_raw_key_desc = "<KP_Right> (scan=94, KMOD_NUM=0)"

    ui.render(surf, buf, sm, numlock_on=False, mouse_pos=(0, 0))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surf, str(out_png))
    pygame.quit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ottentos Pygame Polytonic Editor")
    parser.add_argument("file", nargs="?", help="Optional .gk / .txt UTF-8 file to open")
    parser.add_argument("--headless-selfcheck", type=Path, help="Render self-check screenshot PNG and exit")
    args = parser.parse_args(argv)

    if args.headless_selfcheck is not None:
        run_headless_selfcheck(args.headless_selfcheck)
        return 0

    pygame.display.init()
    pygame.font.init()
    pygame.display.set_caption("Ottentos Polytonic Editor · gr+simple · Breath × Cadence")
    screen = pygame.display.set_mode((1200, 760), pygame.RESIZABLE)
    pygame.key.set_repeat(380, 38)
    try:
        pygame.scrap.init()
    except pygame.error:
        pass

    validator = MatrixValidator()
    sm = OttentosStateMachine(validator)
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
    running = True

    while running:
        numlock_on = bool(pygame.key.get_mods() & pygame.KMOD_NUM)
        sm.sync_numlock(numlock_on)
        mouse_pos = pygame.mouse.get_pos()

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                commit_active_if_any(sm, buf)
                running = False
                break

            if ev.type == pygame.VIDEORESIZE:
                screen = pygame.display.set_mode((max(640, ev.w), max(420, ev.h)), pygame.RESIZABLE)
                continue

            if ev.type == pygame.MOUSEWHEEL:
                buf.scroll_row = max(0, min(max(0, len(buf.lines) - 1), buf.scroll_row - ev.y * 3))
                continue

            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                act = ui.hit_test_toolbar(ev.pos)
                if act is not None:
                    _dispatch_toolbar_action(act, sm, buf, ui)
                    continue
                target = ui.pixel_to_caret(ev.pos, buf, screen.get_width())
                if target is not None:
                    commit_active_if_any(sm, buf)
                    buf.finalize_sigma_at_caret(sm.smart_sigma)
                    buf.row, buf.col = target
                continue

            if ev.type == pygame.KEYDOWN:
                suppress_next_textinput = False
                ev_numlock = bool(ev.mod & pygame.KMOD_NUM)
                ctrl = bool(ev.mod & pygame.KMOD_CTRL) and ev.scancode != pygame.KSCAN_RCTRL
                alt_or_gui = bool(ev.mod & (pygame.KMOD_ALT | pygame.KMOD_GUI))
                shift = bool(ev.mod & pygame.KMOD_SHIFT)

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
                    if token is not None and (sm.compose_armed or token == "Num_Lock"):
                        suppress_next_textinput = True
                        action, payload = sm.handle_keypad_token(token, ev_numlock)
                        if action == "commit" and payload is not None:
                            buf.insert_text(payload, smart_sigma=sm.smart_sigma)
                        elif action == "passthrough_enter":
                            buf.insert_text("\n", smart_sigma=sm.smart_sigma)
                        continue

                # 3. Ctrl shortcuts & function keys
                if ctrl:
                    suppress_next_textinput = True
                    if ev.key == pygame.K_s:
                        commit_active_if_any(sm, buf)
                        saved = buf.save()
                        ui.set_flash(f"Saved {saved}")
                    elif ev.key == pygame.K_n:
                        commit_active_if_any(sm, buf)
                        buf.new_document()
                        ui.set_flash("New scratch buffer")
                    elif ev.key == pygame.K_c:
                        commit_active_if_any(sm, buf)
                        _copy_to_clipboard(buf.full_text(), ui)
                    elif ev.key == pygame.K_v:
                        commit_active_if_any(sm, buf)
                        _paste_from_clipboard(buf, sm.smart_sigma)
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

                if ev.key == pygame.K_F3:
                    ui.show_hud = not ui.show_hud
                    continue
                if ev.key == pygame.K_F4:
                    commit_active_if_any(sm, buf)
                    ui.greek_mode = not ui.greek_mode
                    continue

                # 4. Navigation & editing keys on main board
                if ev.key == pygame.K_ESCAPE:
                    if sm.active is not None:
                        # Reset active vowel marks to bare, or commit bare if already bare
                        cur = sm.current_record()
                        if cur is not None and cur.series != "bare":
                            sm.active.committed_layers.clear()
                            sm.active.working_layer = None
                            sm.active.preview_override = None
                            sm.last_status_note = f"Cleared marks on {sm.active.base}"
                        else:
                            commit_active_if_any(sm, buf)
                    continue

                if ev.key == pygame.K_BACKSPACE:
                    if sm.active is not None:
                        sm.active = None
                        sm.last_status_note = "Deleted active vowel"
                    else:
                        buf.backspace()
                    suppress_next_textinput = True
                    continue

                if ev.key == pygame.K_DELETE:
                    commit_active_if_any(sm, buf)
                    buf.delete_forward()
                    suppress_next_textinput = True
                    continue

                if ev.key == pygame.K_RETURN:
                    commit_active_if_any(sm, buf)
                    buf.insert_text("\n", smart_sigma=sm.smart_sigma)
                    suppress_next_textinput = True
                    continue

                if ev.key == pygame.K_TAB:
                    commit_active_if_any(sm, buf)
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
                    commit_active_if_any(sm, buf)
                    if ev.key == pygame.K_LEFT:
                        buf.move_left(sm.smart_sigma)
                    elif ev.key == pygame.K_RIGHT:
                        buf.move_right(sm.smart_sigma)
                    elif ev.key == pygame.K_UP:
                        buf.move_up(sm.smart_sigma)
                    elif ev.key == pygame.K_DOWN:
                        buf.move_down(sm.smart_sigma)
                    elif ev.key == pygame.K_HOME:
                        buf.move_home(sm.smart_sigma)
                    elif ev.key == pygame.K_END:
                        buf.move_end(sm.smart_sigma)
                    continue

                # 5. Greek Simple (`gr+simple`) scancode mapper (works regardless of OS layout!)
                if ui.greek_mode and not alt_or_gui and ev.scancode in keymap:
                    suppress_next_textinput = True
                    mapping = keymap[ev.scancode]
                    ch = mapping.shifted if shift else mapping.unshifted
                    ui.last_raw_key_desc = f"gr+simple '{ch}' (scan={ev.scancode})"
                    commit_active_if_any(sm, buf)
                    # Check Smart Sigma word re-opening before starting a new vowel nucleus!
                    buf.apply_smart_sigma_before_char(ch, sm.smart_sigma)
                    if sm.compose_armed and validator.is_composable_base(ch):
                        sm.begin_nucleus(ch, buf.line_prefix_before_caret(), ev_numlock)
                    else:
                        buf.insert_text(ch, smart_sigma=sm.smart_sigma)
                    continue

            if ev.type == pygame.TEXTINPUT:
                if suppress_next_textinput:
                    suppress_next_textinput = False
                    continue
                if not ev.text:
                    continue
                ui.last_raw_key_desc = f"TEXT '{ev.text}'"
                for ch in ev.text:
                    commit_active_if_any(sm, buf)
                    buf.apply_smart_sigma_before_char(ch, sm.smart_sigma)
                    if ui.greek_mode and sm.compose_armed and validator.is_composable_base(ch):
                        sm.begin_nucleus(ch, buf.line_prefix_before_caret(), numlock_on)
                    else:
                        buf.insert_text(ch, smart_sigma=sm.smart_sigma if ui.greek_mode else False)

        ui.render(screen, buf, sm, numlock_on, mouse_pos)
        pygame.display.flip()
        clock.tick(60)

    pygame.quit()
    return 0


def _copy_to_clipboard(text: str, ui: EditorUI) -> None:
    try:
        pygame.scrap.put_text(text)
        ui.set_flash(f"Copied {len(text)} chars to clipboard")
    except pygame.error as exc:
        ui.set_flash(f"Clipboard unavailable: {exc}")


def _paste_from_clipboard(buf: TextBuffer, smart_sigma: bool) -> None:
    try:
        if pygame.scrap.has_text():
            txt = pygame.scrap.get_text()
            if txt:
                buf.insert_text(txt, smart_sigma=smart_sigma)
    except pygame.error:
        pass


def _dispatch_toolbar_action(
    act: str, sm: OttentosStateMachine, buf: TextBuffer, ui: EditorUI
) -> None:
    if act == "new":
        commit_active_if_any(sm, buf)
        buf.new_document()
        ui.set_flash("Cleared buffer")
    elif act == "save":
        commit_active_if_any(sm, buf)
        saved = buf.save()
        ui.set_flash(f"Saved {saved}")
    elif act == "copy":
        commit_active_if_any(sm, buf)
        _copy_to_clipboard(buf.full_text(), ui)
    elif act == "toggle_compose":
        if sm.active is not None:
            commit_active_if_any(sm, buf)
        sm.compose_armed = not sm.compose_armed
        sm.last_status_note = "Compose ARMED" if sm.compose_armed else "Compose IDLE"
    elif act == "numlock_info":
        ui.set_flash("Press physical Num_Lock key to switch Fluent (KP_1..9) <-> Preview (KP_Nav)")
    elif act == "toggle_lang":
        commit_active_if_any(sm, buf)
        ui.greek_mode = not ui.greek_mode
    elif act == "toggle_sigma":
        sm.smart_sigma = not sm.smart_sigma
    elif act == "toggle_hud":
        ui.show_hud = not ui.show_hud
    elif act == "font_dec":
        ui.adjust_font_size(-2)
    elif act == "font_inc":
        ui.adjust_font_size(2)
    elif act == "toggle_theme":
        ui.toggle_theme()


if __name__ == "__main__":
    sys.exit(main())

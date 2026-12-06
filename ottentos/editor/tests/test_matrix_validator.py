"""Comprehensive test suite verifying 100% of BREATH_CADENCE_MATRIX.md."""

from __future__ import annotations

from pathlib import Path
import sys
import pygame

EDITOR_DIR = Path(__file__).resolve().parent.parent
if str(EDITOR_DIR) not in sys.path:
    sys.path.insert(0, str(EDITOR_DIR))

from buffer import TextBuffer
from keypad_tokens import is_keypad_scancode, is_multi_key, resolve_keypad_token
from state_machine import OttentosStateMachine
from validator import MatrixValidator


def test_numpad_scancode_dual_tokens() -> None:
    """Verify <KP_1..9> when NUM_LOCK ON vs <KP_End..Prior> when NUM_LOCK OFF."""
    assert resolve_keypad_token(pygame.KSCAN_KP_1, True) == "KP_1"
    assert resolve_keypad_token(pygame.KSCAN_KP_1, False) == "KP_End"
    assert resolve_keypad_token(pygame.KSCAN_KP_5, True) == "KP_5"
    assert resolve_keypad_token(pygame.KSCAN_KP_5, False) == "KP_Begin"
    assert resolve_keypad_token(pygame.KSCAN_KP_7, True) == "KP_7"
    assert resolve_keypad_token(pygame.KSCAN_KP_7, False) == "KP_Home"
    assert resolve_keypad_token(pygame.KSCAN_KP_8, True) == "KP_8"
    assert resolve_keypad_token(pygame.KSCAN_KP_8, False) == "KP_Up"
    assert resolve_keypad_token(pygame.KSCAN_KP_9, True) == "KP_9"
    assert resolve_keypad_token(pygame.KSCAN_KP_9, False) == "KP_Prior"
    assert resolve_keypad_token(pygame.KSCAN_KP_3, False) == "KP_Next"
    assert resolve_keypad_token(pygame.KSCAN_KP_0, False) == "KP_Insert"
    assert resolve_keypad_token(pygame.KSCAN_KP_PERIOD, True) == "KP_Decimal"
    assert resolve_keypad_token(pygame.KSCAN_KP_PERIOD, False) == "KP_Delete"
    assert resolve_keypad_token(pygame.KSCAN_KP_DIVIDE, False) == "KP_Divide"
    assert resolve_keypad_token(pygame.KSCAN_KP_MULTIPLY, True) == "KP_Multiply"
    assert resolve_keypad_token(pygame.KSCAN_NUMLOCKCLEAR, False) == "Num_Lock"
    assert is_keypad_scancode(pygame.KSCAN_KP_4)
    assert is_multi_key(pygame.KSCAN_RCTRL, pygame.K_RCTRL)


def test_3x3_lattice_and_noop_catalog() -> None:
    v = MatrixValidator()

    # Alpha 3x3: Smooth & Rough valid, Diaeresis column all None (no-op)
    assert v.resolve("α", "smooth", "grave").glyph == "ἂ"
    assert v.resolve("α", "rough", "grave").glyph == "ἃ"
    assert v.resolve("α", "diaeresis", "grave") is None
    assert v.resolve("α", "smooth", "circumflex").glyph == "ἆ"
    assert v.resolve("α", "rough", "circumflex").glyph == "ἇ"
    assert v.resolve("α", "smooth", "acute").glyph == "ἄ"
    assert v.resolve("α", "rough", "acute").glyph == "ἅ"

    # Eta 3x3 + Iota Subscript
    assert v.resolve("η", "smooth", "acute").glyph == "ἤ"
    assert v.resolve("η", "rough", "acute").glyph == "ἥ"
    assert v.resolve("η", "none", "circumflex", iota_sub=True).glyph == "ῇ"
    assert v.resolve("η", "rough", "acute", iota_sub=True).glyph == "ᾕ"

    # Short vowels (epsilon, omicron): circumflex, diaeresis, iota_sub all strict None
    for short_v in ("ε", "ο"):
        for ons in ("none", "smooth", "rough", "diaeresis"):
            assert v.resolve(short_v, ons, "circumflex") is None
        assert v.resolve(short_v, "none", "none", iota_sub=True) is None
        assert v.resolve(short_v, "diaeresis", "acute") is None

    # Iota: diaeresis + grave/acute valid; circumflex + diaeresis strict None
    assert v.resolve("ι", "diaeresis", "none").glyph == "ϊ"
    assert v.resolve("ι", "diaeresis", "grave").glyph == "ῒ"
    assert v.resolve("ι", "diaeresis", "acute").glyph == "ΐ"
    assert v.resolve("ι", "diaeresis", "circumflex") is None
    assert v.resolve("ι", "none", "acute", iota_sub=True) is None

    # Upsilon: word-initial smooth is strict None; diphthong_second unlocks ὐ/ὔ/ὒ/ὖ
    for cad in ("none", "grave", "circumflex", "acute"):
        assert v.resolve("υ", "smooth", cad, word_position="initial") is None
    assert v.resolve("υ", "smooth", "none", word_position="diphthong_second").glyph == "ὐ"
    assert v.resolve("υ", "smooth", "acute", word_position="diphthong_second").glyph == "ὔ"
    assert v.resolve("υ", "rough", "acute", word_position="initial").glyph == "ὕ"
    assert v.resolve("υ", "diaeresis", "acute", word_position="initial").glyph == "ΰ"
    assert v.resolve("υ", "diaeresis", "grave", word_position="initial").glyph == "ῢ"
    assert v.resolve("υ", "diaeresis", "circumflex", word_position="initial") is None

    # Rho: word-initial rough ῥ, medial geminate smooth ῤ
    assert v.resolve("ρ", "rough", "none", word_position="initial").glyph == "ῥ"
    assert v.resolve("ρ", "rough", "none", word_position="medial") is None
    assert v.resolve("ρ", "smooth", "none", word_position="medial_rho").glyph == "ῤ"


def test_fluent_mode_and_strict_noops() -> None:
    v = MatrixValidator()
    sm = OttentosStateMachine(v)

    # Fluent order-independent stacking: Smooth (/) + Acute (6) -> ἄ, + Subscript (2) -> ᾄ
    sm.begin_nucleus("α", "", numlock_on=True)
    assert sm.handle_keypad_token("KP_Divide", numlock_on=True) == ("updated", None)
    assert sm.current_glyph() == "ἀ"
    # Second onset (KP_5 diaeresis or KP_Multiply rough) must be strict no-op!
    assert sm.handle_keypad_token("KP_5", numlock_on=True) == ("noop", None)
    assert sm.current_glyph() == "ἀ"
    assert sm.handle_keypad_token("KP_Multiply", numlock_on=True) == ("noop", None)
    assert sm.current_glyph() == "ἀ"
    # Orthogonal cadence stacks cleanly
    assert sm.handle_keypad_token("KP_6", numlock_on=True) == ("updated", None)
    assert sm.current_glyph() == "ἄ"
    assert sm.handle_keypad_token("KP_2", numlock_on=True) == ("updated", None)
    assert sm.current_glyph() == "ᾄ"
    # Undo peels back step by step: ᾄ -> ἄ -> ἀ -> α
    sm.handle_keypad_token("KP_Subtract", numlock_on=True)
    assert sm.current_glyph() == "ἄ"
    sm.handle_keypad_token("KP_Subtract", numlock_on=True)
    assert sm.current_glyph() == "ἀ"
    sm.handle_keypad_token("KP_Subtract", numlock_on=True)
    assert sm.current_glyph() == "α"

    # Short vowel omicron: KP_8 (circumflex) is strict no-op
    sm.begin_nucleus("ο", " ", numlock_on=True)
    assert sm.handle_keypad_token("KP_8", numlock_on=True) == ("noop", None)
    assert sm.current_glyph() == "ο"
    assert sm.handle_keypad_token("KP_Multiply", numlock_on=True) == ("updated", None)
    assert sm.handle_keypad_token("KP_6", numlock_on=True) == ("updated", None)
    assert sm. handle_keypad_token("KP_Enter", numlock_on=True) == ("commit", "ὅ")


def test_preview_and_combinatorial_workflow() -> None:
    v = MatrixValidator()
    sm = OttentosStateMachine(v)

    # Compose eta in Preview mode (numlock_on=False)
    sm.begin_nucleus("η", "", numlock_on=False)
    assert sm.preview_mode is True

    # Audition Smooth vs Rough freely before KP_Insert
    sm.handle_keypad_token("KP_Divide", numlock_on=False)
    assert sm.current_glyph() == "ἠ"
    sm.handle_keypad_token("KP_Multiply", numlock_on=False)
    assert sm.current_glyph() == "ἡ"

    # KP_Insert commits Rough -> combinatorial mode (order-free)
    sm.handle_keypad_token("KP_Insert", numlock_on=False)
    assert sm.active is not None and sm.active.combinatorial is True

    # Now conflicting onset (KP_Divide smooth) is a strict no-op, while KP_Up (circumflex) -> ἧ
    assert sm.handle_keypad_token("KP_Divide", numlock_on=False) == ("noop", None)
    assert sm.current_glyph() == "ἡ"
    assert sm.handle_keypad_token("KP_Up", numlock_on=False) == ("updated", None)
    assert sm.current_glyph() == "ἧ"

    # Prior/Next cycle ONLY legal forms matching committed Rough onset
    ring = sm.current_preview_ring()
    assert all(r.onset == "rough" for r in ring)
    sm.handle_keypad_token("KP_Next", numlock_on=False)
    assert sm.current_record() in ring

    # KP_Home resets all the way back to bare η
    sm.handle_keypad_token("KP_Home", numlock_on=False)
    assert sm.current_glyph() == "η"


def test_diphthong_ouk_and_smart_sigma() -> None:
    v = MatrixValidator()
    sm = OttentosStateMachine(v)
    buf = TextBuffer()

    # Type οὐκ: initial 'ο' followed by 'υ' unlocks smooth breathing on 'υ'
    buf.insert_text("ο", smart_sigma=True)
    sm.begin_nucleus("υ", buf.line_prefix_before_caret(), numlock_on=True)
    assert sm.active is not None and sm.active.word_position == "diphthong_second"
    assert sm.handle_keypad_token("KP_Divide", numlock_on=True) == ("updated", None)
    _, glyph = sm.handle_keypad_token("KP_Enter", numlock_on=True)
    buf.insert_text(glyph or "", smart_sigma=True)
    buf.insert_text("κ ", smart_sigma=True)

    # Smart Sigma: λογοσ + space -> λόγος , then backspace space + ου -> λόγοσου
    buf.insert_text("λόγοσ", smart_sigma=True)
    assert buf.lines[0].endswith("λόγοσ")
    buf.insert_text(" ", smart_sigma=True)
    assert buf.lines[0].endswith("λόγος ")
    buf.backspace()  # remove trailing space
    buf.insert_text("ου", smart_sigma=True)
    assert buf.lines[0].endswith("λόγοσου")

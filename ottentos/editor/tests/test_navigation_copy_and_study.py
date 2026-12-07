"""Tests for v0.2 navigation (CHAR/WORD + explicit double-tap wrap), 3 copy modes,
TTL synthesis, MorphGNT index, 15 ElevenLabs accent narrations, and newest-first fuzzy StudyStore.
"""

from __future__ import annotations

from pathlib import Path
import time

from audio_and_llm import analyze_greek_shape_ollama, synthesize_ttl
from buffer import TextBuffer
from logeion_client import fetch_logeion_entry
from study_store import StudyEntry, StudyStore
from validator import MatrixValidator


def test_char_mode_no_implicit_wrap_and_explicit_double_tap() -> None:
    buf = TextBuffer()
    buf.insert_text("αβ\nγδ", smart_sigma=False)
    buf.set_nav_mode("char")
    buf.row, buf.col = 0, 2  # right edge of line 0

    # First Right at line end MUST NOT wrap
    msg1 = buf.move_right(smart_sigma=False, now_ms=1000)
    assert (buf.row, buf.col) == (0, 2)
    assert "double-tap" in msg1

    # Waiting too long (>550ms) re-arms rather than wrapping stale
    msg_stale = buf.move_right(smart_sigma=False, now_ms=1800)
    assert (buf.row, buf.col) == (0, 2)
    assert "double-tap" in msg_stale

    # Explicit double-tap within window wraps to (1, 0)
    msg_wrap = buf.move_right(smart_sigma=False, now_ms=2050)
    assert (buf.row, buf.col) == (1, 0)
    assert "Wrapped" in msg_wrap

    # Now at left edge of line 1: first Left MUST NOT wrap
    msg_l1 = buf.move_left(smart_sigma=False, now_ms=3000)
    assert (buf.row, buf.col) == (1, 0)
    assert "double-tap" in msg_l1

    # Second Left within window wraps to last char of line 0
    msg_l2 = buf.move_left(smart_sigma=False, now_ms=3250)
    assert (buf.row, buf.col) == (0, 1)
    assert buf.selected_unit()[:2] == ("char", "β")
    assert "Wrapped" in msg_l2


def test_word_mode_horizontal_wrap_and_vertical_closest_word() -> None:
    buf = TextBuffer()
    buf.insert_text(
        "Ἐν ἀρχῇ ἦν ὁ λόγος\n"
        "καὶ θεὸς ἦν πρὸς τὸν\n"
        "πάντα δι' αὐτοῦ ἐγένετο",
        smart_sigma=False,
    )
    buf.set_nav_mode("word")
    buf.row, buf.col = 0, 0
    assert buf.selected_unit()[:2] == ("word", "Ἐν")

    # Step word-by-word across line 0: Ἐν -> ἀρχῇ -> ἦν -> ὁ -> λόγος
    expected = ["ἀρχῇ", "ἦν", "ὁ", "λόγος"]
    for exp in expected:
        buf.move_right(smart_sigma=False, now_ms=100)
        assert buf.selected_unit()[:2] == ("word", exp)

    # At last word "λόγος": single Right stays on "λόγος"
    buf.move_right(smart_sigma=False, now_ms=500)
    assert buf.row == 0 and buf.selected_unit()[:2] == ("word", "λόγος")

    # Explicit second Right wraps to first word of line 1 ("καὶ")
    buf.move_right(smart_sigma=False, now_ms=750)
    assert buf.row == 1 and buf.selected_unit()[:2] == ("word", "καὶ")

    # Move right on line 1 to "πρὸς" (cols 12..16), then test Up & Down closest-word logic!
    buf.move_right(smart_sigma=False, now_ms=1200)  # θεὸς
    buf.move_right(smart_sigma=False, now_ms=1300)  # ἦν
    buf.move_right(smart_sigma=False, now_ms=1400)  # πρὸς
    assert buf.selected_unit()[:2] == ("word", "πρὸς")

    # Up from "πρὸς" (cols 12..16) should pick closest word above on line 0 ("λόγος" at 13..18 or "ὁ" at 11..12)
    buf.move_up(smart_sigma=False)
    assert buf.row == 0
    assert buf.selected_unit()[1] in ("λόγος", "ὁ")

    # Down from "λόγος" (13..18) -> "πρὸς" or "τὸν" on line 1, then Down -> "αὐτοῦ" or "ἐγένετο" on line 2
    buf.row, buf.col = 0, 13  # λόγος (13..18)
    buf.move_down(smart_sigma=False)
    assert buf.row == 1 and buf.selected_unit()[1] in ("πρὸς", "τὸν")
    buf.move_down(smart_sigma=False)
    assert buf.row == 2 and buf.selected_unit()[1] in ("αὐτοῦ", "ἐγένετο")


def test_three_clipboard_copy_modes_and_word_completion() -> None:
    buf = TextBuffer()
    completed = buf.insert_text("θρᾶξφω ", smart_sigma=True)
    # Non-word Greek shape still triggers word-completion cleanly!
    assert completed == ["θρᾶξφω"]

    buf.new_document()
    buf.insert_text("Ἐν ἀρχῇ ἦν ὁ λόγος,\nκαὶ θεὸς ἦν ὁ λόγος.", smart_sigma=False)

    # 1. Entire text
    assert buf.full_text().startswith("Ἐν ἀρχῇ")

    # 2. Section copy (click start word "ἀρχῇ" on row 0, click end word "θεὸς" on row 1)
    buf.start_section_copy()
    st1, _ = buf.handle_word_click_for_copy(0, 4)
    assert st1 == "section_start"
    st2, sec_txt = buf.handle_word_click_for_copy(1, 5)
    assert st2 == "section_copied"
    assert sec_txt == "ἀρχῇ ἦν ὁ λόγος,\nκαὶ θεὸς"
    assert buf.copy_mode is None

    # 3. Series of words + Enter (`finish_series_copy`) — even when starting from CHAR mode or NFD text!
    import unicodedata

    buf.set_nav_mode("char")
    assert buf.selected_unit()[0] == "char"
    buf.start_series_copy()
    # Must immediately switch cursor selection into whole-word mode while picking!
    assert buf.nav_mode == "word"
    assert buf.selected_unit()[0] == "word"

    buf.handle_word_click_for_copy(0, 14)  # λόγος
    buf.handle_word_click_for_copy(0, 3)   # ἀρχῇ
    buf.handle_word_click_for_copy(1, 4)   # θεὸς
    # Clicking ἀρχῇ again unpicks it
    buf.handle_word_click_for_copy(0, 3)
    joined = buf.finish_series_copy()
    assert joined == "λόγος θεὸς"
    assert buf.copy_mode is None
    # Prior nav_mode ("char") is cleanly restored after Enter
    assert buf.nav_mode == "char"

    # Verify NFD decomposed polytonic words never split into single characters
    nfd_word = unicodedata.normalize("NFD", "ἀνθρώπων")
    buf.new_document()
    buf.insert_text(nfd_word, smart_sigma=False)
    spans = buf.words_on_line(0)
    assert len(spans) == 1 and spans[0].text == "ἀνθρώπων"


def test_accent_narrations_morphgnt_ttl_and_newest_first_fuzzy_store(tmp_path: Path, monkeypatch) -> None:
    import study_store

    monkeypatch.setattr(study_store, "FEED_JSONL_PATH", tmp_path / "test_study_feed.jsonl")
    validator = MatrixValidator()
    store = StudyStore(validator)

    # Verify all 15 ElevenLabs accent variations loaded with audio + Ancient & Koine grammar
    accent_items = [e for e in store.entries if e.id.startswith("accent_")]
    assert len(accent_items) == 15
    for e in accent_items:
        wav = e.resolve_audio_path("eleven_wav")
        assert wav is not None and wav.stat().st_size > 10_000, f"Missing WAV for {e.id}"
        assert len(e.grammar_ancient) > 30
        assert len(e.grammar_koine) > 30
        assert len(e.greek_sentence) > 5

    # Verify TTL synthesis works on both non-word shapes and single polytonic characters
    wav_shape = synthesize_ttl("θρᾶξφω", greek_surface="θρᾶξφω")
    assert wav_shape is not None and wav_shape.exists() and wav_shape.stat().st_size > 2000
    wav_char = synthesize_ttl("ᾧ", greek_surface="ᾧ")
    assert wav_char is not None and wav_char.exists() and wav_char.stat().st_size > 2000

    # Verify single-character submit_ttl_breakdown (matrix glyph + non-matrix consonant) never raises
    char_eid = store.submit_ttl_breakdown("ᾧ", unit_kind="char", play_immediately=False)
    char_ent = store.get_entry(char_eid)
    assert char_ent is not None and "U+1FA7" in char_ent.subtitle
    cons_eid = store.submit_ttl_breakdown("λ", unit_kind="char", play_immediately=False)
    assert store.get_entry(cons_eid) is not None

    # Verify local forked MorphGNT + Velora index lookup
    morph = store.get_morph_index()
    hit_logos = morph.lookup_word("λόγος")
    assert any(x["lemma"] == "λόγος" and "word" in x["gloss"] for x in hit_logos["matches"])
    closest_shape = morph.closest_candidates(["λογωσ"])  # non-standard spelling still finds closest NT words!
    assert len(closest_shape) >= 2

    # Verify newest-first ordering and fuzzy search
    t1 = time.time() + 10.0
    t2 = t1 + 5.0
    e_older = StudyEntry(id="test_1", kind="word_ttl", created_ts=t1, greek="ζωή", title="ζωή · life", subtitle="vital life")
    e_newer = StudyEntry(id="test_2", kind="word_ttl", created_ts=t2, greek="θρᾶξφω", title="θρᾶξφω · shape", subtitle="custom cluster")
    store.upsert_entry(e_older, bump_to_top=False)
    store.upsert_entry(e_newer, bump_to_top=False)

    unfiltered = store.search("")
    assert unfiltered[0].id == "test_2"
    assert unfiltered[1].id == "test_1"

    # Diacritic-insensitive Greek fuzzy search & English grammar search
    hits_zoe = store.search("ζωη")
    assert any(h.id == "test_1" for h in hits_zoe)
    hits_dative = store.search("dative subjunctive")
    assert any(h.id == "accent_15_iota_subscript" for h in hits_dative)


def test_live_ollama_and_logeion_integration() -> None:
    # Verify local RTX-3060 Ollama phonetic shape analyzer works on a non-word shape
    res = analyze_greek_shape_ollama("σπλῆνξ", unit_kind="word")
    assert res.get("syllables")
    assert res.get("ttl_speakable")

    # Verify UChicago Logeion client retrieves lexica & caches cleanly
    lres = fetch_logeion_entry("λόγος", hint_lemma="λόγος")
    assert lres.get("lemma") == "λόγος"
    assert len(lres.get("shortdefs", [])) > 0

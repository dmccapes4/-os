"""Unit tests for English morphology decoder, Koine cues, and SQLite store."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import sys

READER_DIR = Path(__file__).resolve().parents[1] / "reader"
sys.path.insert(0, str(READER_DIR))

from morphology import analyze_greek_char, decode_morphgnt, transliterate_koine  # noqa: E402
from sync_client import ReaderStore  # noqa: E402


def test_english_morphgnt_decoder() -> None:
    # ἀρχῇ: N- ----DSF-
    m_noun = decode_morphgnt("N-", "----DSF-")
    assert m_noun.pos_name == "Noun"
    assert "Dative" in m_noun.short_parse
    assert "Singular" in m_noun.short_parse
    assert "Feminine" in m_noun.short_parse
    assert any("indirect object, location, or means" in n for n in m_noun.english_notes)

    # ἦν: V- 3IAI-S--
    m_verb = decode_morphgnt("V-", "3IAI-S--")
    assert "3rd person" in m_verb.short_parse
    assert "Imperfect" in m_verb.short_parse
    assert "Active" in m_verb.short_parse
    assert "Indicative" in m_verb.short_parse


def test_char_and_transliteration_analysis() -> None:
    info = analyze_greek_char("ῇ")
    assert info["letter_name"] == "eta"
    mark_names = [m[0] for m in info["marks"]]
    assert any("Circumflex" in n for n in mark_names)
    assert any("Iota Subscript" in n for n in mark_names)

    # Rough breathing & gamma-nasal
    assert transliterate_koine("ὁ").startswith("h")
    assert "ng" in transliterate_koine("ἄγγελος").lower()


def test_sqlite_store_and_bookmarks(tmp_path: Path) -> None:
    store = ReaderStore(tmp_path)
    # Default study cards seeded automatically
    cards = store.list_study_feed()
    assert len(cards) >= 5

    # Insert sample lemma & passage
    with sqlite3.connect(store.db_path) as conn:
        conn.execute(
            """
            INSERT INTO lexemes (lemma, lemma_plain, pos, gloss, full_citation, strongs)
            VALUES ('λόγος', 'λογος', 'N', 'word, speech, account', 'λόγος, ου, ὁ', '3056')
            """
        )
        conn.commit()

    lex = store.lookup_lemma("λόγος")
    assert lex is not None
    assert "word" in lex["gloss"]
    assert len(store.search_lexicon("λογ", limit=5)) == 1

    (store.texts_dir / "01_john_01.json").write_text(
        json.dumps(
            {
                "doc_id": "01_john_01",
                "title_en": "John 1",
                "subtitle_en": "Prologue",
                "verses": [
                    {
                        "ref": "1:1",
                        "tokens": [
                            {
                                "pos": "P-",
                                "parse": "--------",
                                "surface": "Ἐν",
                                "word": "Ἐν",
                                "norm": "ἐν",
                                "lemma": "ἐν",
                            }
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    doc = store.load_passage("01_john_01")
    assert doc is not None and len(doc.verses) == 1

    store.save_bookmark("01_john_01", 0, 0)
    assert store.load_bookmark() == ("01_john_01", 0, 0)

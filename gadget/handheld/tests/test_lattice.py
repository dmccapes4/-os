"""Unit tests for 3x3 Breath x Cadence + KP_2 Iota Subscript composition lattice."""

from __future__ import annotations

from pathlib import Path
import sys
import unicodedata

READER_DIR = Path(__file__).resolve().parents[1] / "reader"
sys.path.insert(0, str(READER_DIR))

from lattice import PolytonicLattice  # noqa: E402


def test_nfc_eta_rough_acute_and_iota_subscript() -> None:
    lat = PolytonicLattice()
    # Select eta (index 2 in α ε η ι ο υ ω ρ)
    lat.base_idx = 2
    assert lat.current_base == "η"

    rec1 = lat.apply_kp_token("KP_Multiply")  # Rough breathing -> ἡ
    assert rec1 is not None and rec1.glyph == unicodedata.normalize("NFC", "ἡ")

    rec2 = lat.apply_kp_token("KP_6")  # + Acute -> ἥ
    assert rec2 is not None and rec2.glyph == unicodedata.normalize("NFC", "ἥ")

    rec3 = lat.apply_kp_token("KP_2")  # + Iota Subscript -> ᾕ
    assert rec3 is not None and rec3.glyph == unicodedata.normalize("NFC", "ᾕ")
    assert rec3.glyph == "\u1f95"


def test_illegal_combinations_are_strict_noop() -> None:
    lat = PolytonicLattice()
    # Epsilon (index 1) is always short -> circumflex (KP_8) and iota subscript (KP_2) are illegal!
    lat.base_idx = 1
    assert lat.current_base == "ε"
    assert lat.apply_kp_token("KP_8") is None
    assert lat.apply_kp_token("KP_2") is None
    assert lat.current_record() is not None
    assert lat.current_record().glyph == "ε"

    # Rho (index 7) word-initial allows rough breathing (ῥ), forbids accents/subscripts
    lat.base_idx = 7
    assert lat.current_base == "ρ"
    r_rough = lat.apply_kp_token("KP_Multiply")
    assert r_rough is not None and r_rough.glyph == "ῥ"
    assert lat.apply_kp_token("KP_6") is None
    assert lat.current_record().glyph == "ῥ"


def test_diaeresis_only_on_iota_and_upsilon() -> None:
    lat = PolytonicLattice()
    # Alpha + KP_5 -> strict no-op
    lat.base_idx = 0
    assert lat.apply_kp_token("KP_5") is None

    # Iota (index 3) in medial position + KP_5 -> ϊ, + KP_6 -> ΐ
    lat.base_idx = 3
    lat.word_position = "medial"
    r_dia = lat.apply_kp_token("KP_5")
    assert r_dia is not None and r_dia.glyph == "ϊ"
    r_dia_acu = lat.apply_kp_token("KP_6")
    assert r_dia_acu is not None and r_dia_acu.glyph == "ΐ"

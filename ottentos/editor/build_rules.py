#!/usr/bin/env python3
"""Generate and canonically verify per-letter Ottentos JSONL tables in rules/*.jsonl."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

RULES_DIR = Path(__file__).resolve().parent / "rules"

# Combining diacritics (used to synthesize + NFC-verify every legal polytonic form)
CMB_SMOOTH = "\u0313"      # ̓ COMBINING COMMA ABOVE (psili)
CMB_ROUGH = "\u0314"       # ̔ COMBINING REVERSED COMMA ABOVE (daseia)
CMB_DIAERESIS = "\u0308"   # ̈ COMBINING DIAERESIS (dialytika)
CMB_GRAVE = "\u0300"       # ̀ COMBINING GRAVE ACCENT (varia)
CMB_ACUTE = "\u0301"       # ́ COMBINING ACUTE ACCENT (oxia/tonos)
CMB_CIRCUM = "\u0342"      # ͂ COMBINING GREEK PERISPOMENI
CMB_IOTASUB = "\u0345"     # ͅ COMBINING GREEK YPOGEGRAMMENI

VOWEL_SPECS = [
    {
        "letter": "alpha",
        "lower": "α",
        "upper": "Α",
        "long_capable": True,
        "iota_capable": True,
        "diaeresis_capable": False,
        "smooth_positions": ["any"],
        "cue_plain": "ah",
        "cue_rough": "hah",
    },
    {
        "letter": "epsilon",
        "lower": "ε",
        "upper": "Ε",
        "long_capable": False,  # short: circumflex is strict no-op
        "iota_capable": False,
        "diaeresis_capable": False,
        "smooth_positions": ["any"],
        "cue_plain": "eh",
        "cue_rough": "heh",
    },
    {
        "letter": "eta",
        "lower": "η",
        "upper": "Η",
        "long_capable": True,
        "iota_capable": True,
        "diaeresis_capable": False,
        "smooth_positions": ["any"],
        "cue_plain": "ay",
        "cue_rough": "hay",
    },
    {
        "letter": "iota",
        "lower": "ι",
        "upper": "Ι",
        "long_capable": True,
        "iota_capable": False,
        "diaeresis_capable": True,
        "smooth_positions": ["any"],
        "cue_plain": "ih/ee",
        "cue_rough": "hih/hee",
    },
    {
        "letter": "omicron",
        "lower": "ο",
        "upper": "Ο",
        "long_capable": False,  # short: circumflex is strict no-op
        "iota_capable": False,
        "diaeresis_capable": False,
        "smooth_positions": ["any"],
        "cue_plain": "o",
        "cue_rough": "ho",
    },
    {
        "letter": "upsilon",
        "lower": "υ",
        "upper": "Υ",
        "long_capable": True,
        "iota_capable": False,
        "diaeresis_capable": True,
        # Word-initial υ: smooth column is strict no-op; smooth only legal as 2nd vowel of diphthong (αὐ, εὐ, οὐ, ηὐ)
        "smooth_positions": ["diphthong_second"],
        "cue_plain": "u/oo",
        "cue_rough": "hoo",
    },
    {
        "letter": "omega",
        "lower": "ω",
        "upper": "Ω",
        "long_capable": True,
        "iota_capable": True,
        "diaeresis_capable": False,
        "smooth_positions": ["any"],
        "cue_plain": "oh",
        "cue_rough": "hoh",
    },
]


def compose_precomposed(base: str, onset: str, cadence: str, iota_sub: bool) -> str | None:
    """Return single-codepoint NFC Greek character if precomposed in Unicode, else None."""
    s = base
    if onset == "smooth":
        s += CMB_SMOOTH
    elif onset == "rough":
        s += CMB_ROUGH
    elif onset == "diaeresis":
        s += CMB_DIAERESIS

    if cadence == "grave":
        s += CMB_GRAVE
    elif cadence == "acute":
        s += CMB_ACUTE
    elif cadence == "circumflex":
        s += CMB_CIRCUM

    if iota_sub:
        s += CMB_IOTASUB

    nfc = unicodedata.normalize("NFC", s)
    if len(nfc) != 1:
        return None
    return nfc


def classify_series(onset: str, cadence: str) -> str:
    if onset == "none" and cadence == "none":
        return "bare"
    if onset == "none" and cadence != "none":
        return "series1_medial"
    if onset != "none" and cadence == "none":
        return "series2_onset"
    return "grid_3x3"


def make_label(letter: str, case: str, onset: str, cadence: str, iota_sub: bool) -> str:
    parts = [letter if case == "lower" else letter.upper()]
    if onset != "none":
        parts.append(onset)
    if cadence != "none":
        parts.append(cadence)
    if iota_sub:
        parts.append("iota subscript" if case == "lower" else "iota adscript")
    if len(parts) == 1:
        parts.append("bare")
    return ", ".join([parts[0], " + ".join(parts[1:])])


def build_vowel_rows(spec: dict) -> list[dict]:
    rows: list[dict] = []
    letter = spec["letter"]
    for case in ("lower", "upper"):
        base = spec[case]
        for iota_sub in (False, True):
            if iota_sub and not spec["iota_capable"]:
                continue
            for onset in ("none", "smooth", "rough", "diaeresis"):
                if onset == "diaeresis" and not spec["diaeresis_capable"]:
                    continue
                for cadence in ("none", "grave", "circumflex", "acute"):
                    # Strict BREATH_CADENCE_MATRIX no-op rules:
                    if cadence == "circumflex" and not spec["long_capable"]:
                        continue
                    if cadence == "circumflex" and onset == "diaeresis":
                        continue
                    # Uppercase Greek does not have precomposed unbreathing circumflex or unbreathing diaeresis+accent
                    glyph = compose_precomposed(base, onset, cadence, iota_sub)
                    if glyph is None:
                        continue

                    if onset == "smooth":
                        allowed = list(spec["smooth_positions"])
                    else:
                        allowed = ["any"]

                    raw_cue = spec["cue_rough"] if onset == "rough" else spec["cue_plain"]
                    cue = raw_cue.upper() if cadence != "none" else raw_cue

                    rows.append(
                        {
                            "letter": letter,
                            "case": case,
                            "base": base,
                            "glyph": glyph,
                            "cp": f"U+{ord(glyph):04X}",
                            "onset": onset,
                            "cadence": cadence,
                            "iota_sub": iota_sub,
                            "series": classify_series(onset, cadence),
                            "allowed_positions": allowed,
                            "cue": cue,
                            "label": make_label(letter, case, onset, cadence, iota_sub),
                        }
                    )
    return rows


def build_rho_rows() -> list[dict]:
    rows = [
        {
            "letter": "rho",
            "case": "lower",
            "base": "ρ",
            "glyph": "ρ",
            "cp": "U+03C1",
            "onset": "none",
            "cadence": "none",
            "iota_sub": False,
            "series": "bare",
            "allowed_positions": ["any"],
            "cue": "r",
            "label": "rho, bare",
        },
        {
            "letter": "rho",
            "case": "lower",
            "base": "ρ",
            "glyph": "ῥ",
            "cp": "U+1FE5",
            "onset": "rough",
            "cadence": "none",
            "iota_sub": False,
            "series": "series2_onset",
            "allowed_positions": ["initial"],
            "cue": "rh",
            "label": "rho, rough (word-initial)",
        },
        {
            "letter": "rho",
            "case": "lower",
            "base": "ρ",
            "glyph": "ῤ",
            "cp": "U+1FE4",
            "onset": "smooth",
            "cadence": "none",
            "iota_sub": False,
            "series": "series2_onset",
            "allowed_positions": ["medial_rho"],
            "cue": "r",
            "label": "rho, smooth (medial geminate ῤῥ)",
        },
        {
            "letter": "rho",
            "case": "upper",
            "base": "Ρ",
            "glyph": "Ρ",
            "cp": "U+03A1",
            "onset": "none",
            "cadence": "none",
            "iota_sub": False,
            "series": "bare",
            "allowed_positions": ["any"],
            "cue": "R",
            "label": "RHO, bare",
        },
        {
            "letter": "rho",
            "case": "upper",
            "base": "Ρ",
            "glyph": "Ῥ",
            "cp": "U+1FEC",
            "onset": "rough",
            "cadence": "none",
            "iota_sub": False,
            "series": "series2_onset",
            "allowed_positions": ["initial"],
            "cue": "RH",
            "label": "RHO, rough (word-initial)",
        },
    ]
    return rows


def build_keymap_gr_simple() -> list[dict]:
    """Exact XKB Greek (simple) `gr+simple` table + Smart Sigma & clean punctuation."""
    pairs = [
        ("KSCAN_Q", ";", ":", "punct"),
        ("KSCAN_W", "ς", "Σ", "sigma_final_explicit"),
        ("KSCAN_E", "ε", "Ε", "vowel"),
        ("KSCAN_R", "ρ", "Ρ", "rho"),
        ("KSCAN_T", "τ", "Τ", "consonant"),
        ("KSCAN_Y", "υ", "Υ", "vowel"),
        ("KSCAN_U", "θ", "Θ", "consonant"),
        ("KSCAN_I", "ι", "Ι", "vowel"),
        ("KSCAN_O", "ο", "Ο", "vowel"),
        ("KSCAN_P", "π", "Π", "consonant"),
        ("KSCAN_A", "α", "Α", "vowel"),
        ("KSCAN_S", "σ", "Σ", "sigma_smart"),
        ("KSCAN_D", "δ", "Δ", "consonant"),
        ("KSCAN_F", "φ", "Φ", "consonant"),
        ("KSCAN_G", "γ", "Γ", "consonant"),
        ("KSCAN_H", "η", "Η", "vowel"),
        ("KSCAN_J", "ξ", "Ξ", "consonant"),
        ("KSCAN_K", "κ", "Κ", "consonant"),
        ("KSCAN_L", "λ", "Λ", "consonant"),
        ("KSCAN_SEMICOLON", "·", ";", "punct"),
        ("KSCAN_Z", "ζ", "Ζ", "consonant"),
        ("KSCAN_X", "χ", "Χ", "consonant"),
        ("KSCAN_C", "ψ", "Ψ", "consonant"),
        ("KSCAN_V", "ω", "Ω", "vowel"),
        ("KSCAN_B", "β", "Β", "consonant"),
        ("KSCAN_N", "ν", "Ν", "consonant"),
        ("KSCAN_M", "μ", "Μ", "consonant"),
    ]
    return [
        {"scancode_name": sc, "unshifted": lo, "shifted": hi, "role": role}
        for sc, lo, hi, role in pairs
    ]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main() -> None:
    RULES_DIR.mkdir(parents=True, exist_ok=True)
    for spec in VOWEL_SPECS:
        rows = build_vowel_rows(spec)
        out = RULES_DIR / f"{spec['letter']}.jsonl"
        write_jsonl(out, rows)
        print(f"Wrote {out.name:16s}: {len(rows):2d} forms")

    rho_rows = build_rho_rows()
    write_jsonl(RULES_DIR / "rho.jsonl", rho_rows)
    print(f"Wrote {'rho.jsonl':16s}: {len(rho_rows):2d} forms")

    km_rows = build_keymap_gr_simple()
    write_jsonl(RULES_DIR / "keymap_gr_simple.jsonl", km_rows)
    print(f"Wrote {'keymap_gr_simple.jsonl':22s}: {len(km_rows):2d} keys")


if __name__ == "__main__":
    main()

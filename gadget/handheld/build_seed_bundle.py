#!/usr/bin/env python3
"""Compile a compact offline Koine Greek corpus & 5,466-lemma English lexicon from MorphGNT."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys
import unicodedata

READER_DIR = Path(__file__).resolve().parent / "reader"
sys.path.insert(0, str(READER_DIR))

from morphology import DEFAULT_STUDY_CARDS  # noqa: E402
from sync_client import ReaderStore  # noqa: E402

MORPHGNT_ROOT = Path("/home/lucifer-chains/dev/GrammaticalGeometrySpaceDriver/morphgnt")
SBLGNT_DIR = MORPHGNT_ROOT / "sblgnt"
LEXEMES_YAML = MORPHGNT_ROOT / "lexicon" / "lexemes.yaml"

PASSAGE_SPECS: list[tuple[str, str, int, str, str]] = [
    ("01_john_01", "64-Jn-morphgnt.txt", 1, "John 1", "Prologue: The Logos & First Disciples"),
    ("02_john_02", "64-Jn-morphgnt.txt", 2, "John 2", "Cana & the Temple"),
    ("03_john_03", "64-Jn-morphgnt.txt", 3, "John 3", "Nicodemus & Born from Above"),
    ("04_john_04", "64-Jn-morphgnt.txt", 4, "John 4", "The Woman of Samaria"),
    ("05_1john_01", "83-1Jn-morphgnt.txt", 1, "1 John 1", "Fellowship in the Light"),
    ("06_1john_02", "83-1Jn-morphgnt.txt", 2, "1 John 2", "Walking in the Light"),
    ("07_1john_03", "83-1Jn-morphgnt.txt", 3, "1 John 3", "Children of God"),
    ("08_1john_04", "83-1Jn-morphgnt.txt", 4, "1 John 4", "God Is Love (Ὁ θεὸς ἀγάπη ἐστίν)"),
    ("09_1john_05", "83-1Jn-morphgnt.txt", 5, "1 John 5", "Overcoming the World"),
    ("10_matthew_04", "61-Mt-morphgnt.txt", 4, "Matthew 4", "Wilderness Testing & Galilee"),
    ("11_matthew_05", "61-Mt-morphgnt.txt", 5, "Matthew 5", "Sermon on the Mount · Beatitudes"),
    ("12_matthew_06", "61-Mt-morphgnt.txt", 6, "Matthew 6", "Sermon on the Mount · The Lord's Prayer"),
    ("13_matthew_07", "61-Mt-morphgnt.txt", 7, "Matthew 7", "Sermon on the Mount · Two Foundations"),
    ("14_mark_01", "62-Mk-morphgnt.txt", 1, "Mark 1", "Beginning of the Gospel"),
]


def parse_lexemes_yaml(yaml_path: Path) -> list[dict[str, str]]:
    """Parse MorphGNT flat 4-space-indented lexemes.yaml using pure stdlib."""
    records: list[dict[str, str]] = []
    cur_lemma: str | None = None
    cur_fields: dict[str, str] = {}

    def flush() -> None:
        if cur_lemma is not None:
            lemma_nfc = unicodedata.normalize("NFC", cur_lemma)
            records.append(
                {
                    "lemma": lemma_nfc,
                    "lemma_plain": ReaderStore.strip_accents(lemma_nfc),
                    "pos": cur_fields.get("pos", ""),
                    "gloss": cur_fields.get("gloss", ""),
                    "full_citation": cur_fields.get("full-citation-form", lemma_nfc),
                    "danker_entry": cur_fields.get("danker-entry", ""),
                    "dodson_entry": cur_fields.get("dodson-entry", ""),
                    "strongs": cur_fields.get("strongs", ""),
                    "morphcat": cur_fields.get("mounce-morphcat", ""),
                }
            )

    for raw in yaml_path.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw.startswith(" ") and raw.endswith(":"):
            flush()
            cur_lemma = raw[:-1].strip().strip("'\"")
            cur_fields = {}
        elif raw.startswith("    ") and ":" in raw:
            k, v = raw.strip().split(":", 1)
            val = v.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                val = val[1:-1]
            cur_fields[k.strip()] = unicodedata.normalize("NFC", val)
    flush()
    return records


def extract_chapter(sblgnt_file: Path, chapter: int) -> list[dict[str, object]]:
    verses_map: dict[int, list[dict[str, str]]] = {}
    for raw in sblgnt_file.read_text(encoding="utf-8").splitlines():
        parts = raw.split()
        if len(parts) < 7:
            continue
        bcv, pos, parse, surface, word, norm, lemma = parts[:7]
        ch = int(bcv[2:4])
        vs = int(bcv[4:6])
        if ch != chapter:
            continue
        verses_map.setdefault(vs, []).append(
            {
                "pos": pos,
                "parse": parse,
                "surface": unicodedata.normalize("NFC", surface),
                "word": unicodedata.normalize("NFC", word),
                "norm": unicodedata.normalize("NFC", norm),
                "lemma": unicodedata.normalize("NFC", lemma),
            }
        )
    return [
        {"ref": f"{chapter}:{vs}", "tokens": verses_map[vs]}
        for vs in sorted(verses_map)
    ]


def build_bundle(out_dir: Path) -> None:
    store = ReaderStore(out_dir)
    lexemes = parse_lexemes_yaml(LEXEMES_YAML)

    with sqlite3.connect(store.db_path) as conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO lexemes
                (lemma, lemma_plain, pos, gloss, full_citation, danker_entry, dodson_entry, strongs, morphcat)
            VALUES
                (:lemma, :lemma_plain, :pos, :gloss, :full_citation, :danker_entry, :dodson_entry, :strongs, :morphcat)
            """,
            lexemes,
        )
        # Seed core John 1 vocabulary cards alongside accent cards
        starter_words = [
            (
                "WORD · John 1:1",
                "λόγος, ὁ — word, speech, account, reason",
                "λόγος (Noun · Masc 2nd Declension)",
                "Pronounced LO-gos · Root of dialogue, logic; in John 1:1 the living Word.",
                "Nom Sg ὁ λόγος · Gen τοῦ λόγου · Dat τῷ λόγῳ · Acc τὸν λόγον (compare πρὸς τὸν θεόν).",
                "λόγος",
            ),
            (
                "WORD · John 1:1",
                "ἀρχή, ἡ — beginning, origin, first principle",
                "ἀρχή (Noun · Fem 1st Declension)",
                "Pronounced ar-KHĒ · In Ἐν ἀρχῇ, the iota subscript (ῇ) marks Dative Singular after ἐν.",
                "Ἐν ἀρχῇ ἦν ὁ λόγος — 'In [the] beginning was the Word' (echoing Genesis 1:1 LXX).",
                "Ἐν ἀρχῇ",
            ),
            (
                "WORD · John 1:4",
                "ζωή, ἡ — life, living vitality",
                "ζωή (Noun · Fem 1st Declension)",
                "Pronounced zō-Ē · Contrast βίος (manner/course of life) with ζωή (vital life itself).",
                "ἐν αὐτῷ ζωὴ ἦν, καὶ ἡ ζωὴ ἦν τὸ φῶς τῶν ἀνθρώπων — 'In him was life...'",
                "ζωή",
            ),
            (
                "WORD · John 1:4",
                "φῶς, φωτός, τό — light",
                "φῶς (Noun · Neuter 3rd Declension)",
                "Pronounced PHŌS · Circumflex (ῶ) marks the contracted long vowel (from φάος).",
                "καὶ τὸ φῶς ἐν τῇ σκοτίᾳ φαίνει — 'And the light shines in the darkness' (John 1:5).",
                "τὸ φῶς",
            ),
        ]
        for card in DEFAULT_STUDY_CARDS:
            conn.execute(
                """
                INSERT OR REPLACE INTO study_feed (kind, greek, title, cue, detail, speak)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (card["kind"], card["greek"], card["title"], card["cue"], card["detail"], card["speak"]),
            )
        for kind, greek, title, cue, detail, speak in starter_words:
            conn.execute(
                """
                INSERT OR REPLACE INTO study_feed (kind, greek, title, cue, detail, speak)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (kind, greek, title, cue, detail, speak),
            )
        conn.commit()

    manifest_docs: list[dict[str, object]] = []
    for doc_id, fname, ch, title_en, subtitle_en in PASSAGE_SPECS:
        verses = extract_chapter(SBLGNT_DIR / fname, ch)
        doc_payload = {
            "doc_id": doc_id,
            "title_en": title_en,
            "subtitle_en": subtitle_en,
            "verses": verses,
        }
        (store.texts_dir / f"{doc_id}.json").write_text(
            json.dumps(doc_payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        token_count = sum(len(v["tokens"]) for v in verses)
        manifest_docs.append(
            {"doc_id": doc_id, "title_en": title_en, "verses": len(verses), "tokens": token_count}
        )

    store.manifest_path.write_text(
        json.dumps(
            {
                "version": "2026.12.08",
                "lexemes_count": len(lexemes),
                "passages": manifest_docs,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Built Koine seed bundle at {out_dir}: {len(lexemes)} lemmas, {len(manifest_docs)} chapters.")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build Koine Greek seed bundle")
    ap.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent / "seed_data",
        help="Target directory for texts/, lexicon.sqlite, and manifest.json",
    )
    args = ap.parse_args()
    build_bundle(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Load the entire Book of Matthew (greekbible.com + GGSD + UChicago Logeion + ElevenLabs v3).

Stages (all idempotent & resumable on disk):
  1. Fetch all 28 chapters (1,068 verses) from https://greekbible.com/matthew/{1..28},
     preserving exact greekbible.com surface punctuation, tooltips, lemmas, Beta Code roots,
     and MorphGNT POS/parse codes. Re-indexes Mark/John/1 John cleanly after Matthew 1–28.
  2. Sync all available Matthew verse runs (decoding.json + report.md) from
     https://ggsd.fullmetalpacket.app into zlib-compressed SQLite rows (ggsd_verses).
  3. Concurrently:
       (a) Cache UChicago Logeion (/detail?w=<lemma>) for all ~1,680 unique Matthew lemmas
           at polite ~1 req/s into normalized zlib-compressed SQLite (logeion_lemmas).
       (b) Synthesize ElevenLabs eleven_v3 (language_code="el", Matilda) MP3s + character
           timestamp alignments (/with-timestamps) for all 1,068 Matthew verses AND
           standalone MP3s for all ~4,200 unique spoken Greek forms & lemmas.
"""

from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request

HANDHELD_DIR = Path(__file__).resolve().parent
READER_DIR = HANDHELD_DIR / "reader"
for _p in (HANDHELD_DIR, READER_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from audio import KoineAudioPlayer  # noqa: E402
from build_seed_bundle import LEXEMES_YAML, SBLGNT_DIR, extract_chapter, parse_lexemes_yaml  # noqa: E402
from ggsd_sync import DEFAULT_GGSD_URL, sync_ggsd_from_server  # noqa: E402
from load_matthew_4_10 import (  # noqa: E402
    ELEVEN_VOICE_ID,
    MATTHEW_4_10_GREEKBIBLE,
    load_elevenlabs_api_key,
    write_matthew_4_10_passages,
)
from logeion_sync import clean_greek_token, fetch_logeion_lemma, grave_to_acute  # noqa: E402
from sync_client import ReaderStore, build_clauses_from_alignment  # noqa: E402

MATTHEW_SUBTITLES: dict[int, str] = {
    1: "Genealogy of Jesus the Messiah & Birth Narrative",
    2: "The Magi, Flight to Egypt & Return to Nazareth",
    3: "John the Baptist & Baptism of Jesus",
    4: "Wilderness Testing (4:10 Ὕπαγε, Σατανᾶ·) & First Disciples",
    5: "Sermon on the Mount · Beatitudes & Fulfilling the Law",
    6: "Sermon on the Mount · Secret Giving & The Lord's Prayer",
    7: "Sermon on the Mount · Narrow Gate & Two Foundations",
    8: "Healings, Calming the Sea & Gadarene Demoniacs",
    9: "Paralytic, Call of Matthew & Harvest Workers",
    10: "Commissioning & Sending of the Twelve",
    11: "Messengers from John & 'Come to Me, All Who Labor'",
    12: "Lord of the Sabbath, Servant of Isaiah & Sign of Jonah",
    13: "Parables of the Kingdom (Sower, Wheat & Tares, Pearl)",
    14: "Feeding the Five Thousand & Walking on the Sea",
    15: "Tradition of the Elders, Canaanite Woman & Four Thousand",
    16: "Confession at Caesarea Philippi & Taking Up the Cross",
    17: "The Transfiguration & Temple Tax",
    18: "Humility, Lost Sheep & Unforgiving Servant",
    19: "Marriage, Children & Rich Young Ruler",
    20: "Laborers in the Vineyard & Request of Zebedee's Sons",
    21: "Entry into Jerusalem, Temple Cleansing & Two Sons",
    22: "Wedding Banquet, Caesar's Coin & Greatest Commandment",
    23: "Seven Woes & Lament over Jerusalem",
    24: "Olivet Discourse · Signs of the End & Watchfulness",
    25: "Ten Virgins, Talents (25:18) & Sheep and Goats",
    26: "Passover, Gethsemane & Sanhedrin Trial",
    27: "Pilate, Golgotha, Crucifixion & Burial",
    28: "The Resurrection & Great Commission",
}

EXTRA_PASSAGES: tuple[tuple[str, str, int, str, str, str], ...] = (
    ("40_mark_01", "62-Mk-morphgnt.txt", 1, "Mark 1", "Beginning of the Gospel", "Mark"),
    ("43_john_01", "64-Jn-morphgnt.txt", 1, "John 1", "Prologue: The Logos & First Disciples", "John"),
    ("43_john_02", "64-Jn-morphgnt.txt", 2, "John 2", "Cana & the Temple", "John"),
    ("43_john_03", "64-Jn-morphgnt.txt", 3, "John 3", "Nicodemus & Born from Above", "John"),
    ("43_john_04", "64-Jn-morphgnt.txt", 4, "John 4", "The Woman of Samaria", "John"),
    ("62_1john_01", "83-1Jn-morphgnt.txt", 1, "1 John 1", "Fellowship in the Light", "1 John"),
    ("62_1john_02", "83-1Jn-morphgnt.txt", 2, "1 John 2", "Walking in the Light", "1 John"),
    ("62_1john_03", "83-1Jn-morphgnt.txt", 3, "1 John 3", "Children of God", "1 John"),
    ("62_1john_04", "83-1Jn-morphgnt.txt", 4, "1 John 4", "God Is Love (Ὁ θεὸς ἀγάπη ἐστίν)", "1 John"),
    ("62_1john_05", "83-1Jn-morphgnt.txt", 5, "1 John 5", "Overcoming the World", "1 John"),
)

LEGACY_DOC_IDS: tuple[str, ...] = (
    "01_john_01", "02_john_02", "03_john_03", "04_john_04",
    "05_1john_01", "06_1john_02", "07_1john_03", "08_1john_04", "09_1john_05",
    "10_matthew_04", "11_matthew_05", "12_matthew_06", "13_matthew_07", "14_mark_01",
)

ARTICLE_LEMMAS = {"ὁ"}
PRONOUN_LEMMAS = {"αὐτός", "ἐγώ", "σύ", "οὗτος", "ἐκεῖνος", "ὅς", "τίς", "τις", "ἑαυτοῦ", "ἐμός", "σός", "ἡμέτερος", "ὑμέτερος", "ὅστις", "ἀλλήλων"}
CONJ_LEMMAS = {"καί", "δέ", "γάρ", "ἀλλά", "οὖν", "ὅτι", "ἵνα", "ἐάν", "εἰ", "ὡς", "ὥστε", "μήτε", "οὔτε", "ή", "ἤ", "τε", "μέν", "καθώς", "ὅπως", "πλήν"}
PREP_LEMMAS = {"ἐν", "εἰς", "ἐκ", "ἐξ", "ἀπό", "πρός", "διά", "κατά", "μετά", "περί", "ὑπό", "ὑπέρ", "ἐπί", "παρά", "σύν", "ἀντί", "πρó", "πρό", "ἕως", "ἔμπροσθεν", "ὀπίσω", "ἔξω", "χωρίς", "ἄχρι"}


def infer_pos(parse: str, lemma: str) -> str:
    p = (parse or "--------").upper().ljust(8, "-")
    if p[1] in "PIFAXY" or p[3] in "IDSONP":
        return "V-"
    if lemma in ARTICLE_LEMMAS:
        return "RA"
    if lemma in PRONOUN_LEMMAS:
        return "RP"
    if lemma in CONJ_LEMMAS:
        return "C-"
    if lemma in PREP_LEMMAS:
        return "P-"
    if p[4] in "NGDAV":
        return "N-"
    return "D-"


def load_morphgnt_matthew_map() -> dict[tuple[int, int], list[dict[str, str]]]:
    mt_path = SBLGNT_DIR / "61-Mt-morphgnt.txt"
    out: dict[tuple[int, int], list[dict[str, str]]] = {}
    if not mt_path.is_file():
        return out
    for raw in mt_path.read_text(encoding="utf-8").splitlines():
        parts = raw.split()
        if len(parts) < 7:
            continue
        bcv, pos, parse, surface, word, norm, lemma = parts[:7]
        ch = int(bcv[2:4])
        vs = int(bcv[4:6])
        out.setdefault((ch, vs), []).append({
            "pos": pos,
            "parse": parse,
            "surface": unicodedata.normalize("NFC", surface),
            "word": unicodedata.normalize("NFC", word),
            "norm": unicodedata.normalize("NFC", norm),
            "lemma": unicodedata.normalize("NFC", lemma),
        })
    return out


def parse_greekbible_chapter_html(html_text: str) -> list[tuple[str, list[dict[str, str]]]]:
    m = re.search(r"passage:\[(.*?)\],\s*\w+:", html_text, re.S)
    if not m:
        m = re.search(r"passage:\[(.*?)\]\s*\}", html_text, re.S)
    if not m:
        raise RuntimeError("Could not locate SvelteKit passage:[...] in greekbible.com HTML")
    raw_arr = m.group(1)
    tooltips = re.findall(
        r'<span[^>]*data-over-tt="([^"]*)"[^>]*class="word [^"]*"[^>]*>(.*?)</span>',
        html_text,
        re.S,
    )
    verses: list[tuple[str, list[dict[str, str]]]] = []
    cur_v: str | None = None
    cur_toks: list[dict[str, str]] = []
    item_re = re.compile(r"\{([^{}]+)\}")
    tt_idx = 0
    for im in item_re.finditer(raw_arr):
        body = im.group(1)
        vm = re.search(r'verseNumber:"([^"]+)"', body)
        if vm:
            if cur_v is not None:
                verses.append((cur_v, cur_toks))
            cur_v = vm.group(1)
            cur_toks = []
            continue
        wm = re.search(r'word:"((?:\\.|[^"\\])*)"', body)
        pm = re.search(r'parsing:"((?:\\.|[^"\\])*)"', body)
        lm = re.search(r'lemma:"((?:\\.|[^"\\])*)"', body)
        rm = re.search(r'root:"((?:\\.|[^"\\])*)"', body)
        if wm:
            surf = unicodedata.normalize("NFC", json.loads(f'"{wm.group(1)}"').strip())
            parse = (json.loads(f'"{pm.group(1)}"') if pm else "--------").upper()
            lemma = unicodedata.normalize("NFC", (json.loads(f'"{lm.group(1)}"') if lm else surf).strip())
            root = json.loads(f'"{rm.group(1)}"') if rm else ""
            tt_gloss = tooltips[tt_idx][0].strip() if tt_idx < len(tooltips) else ""
            tt_idx += 1
            cur_toks.append({
                "surface": surf,
                "parse": parse,
                "lemma": lemma,
                "root_beta": root,
                "gloss_gb": tt_gloss,
            })
    if cur_v is not None:
        verses.append((cur_v, cur_toks))
    return verses


def ensure_morphgnt_lexemes_and_notes(store: ReaderStore) -> None:
    with sqlite3.connect(store.db_path) as conn:
        cnt = (conn.execute("SELECT COUNT(*) FROM lexemes").fetchone() or (0,))[0]
    if cnt < 5000 and LEXEMES_YAML.is_file():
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
            conn.commit()

    note_file = store.notes_dir / "00_textual_basis_and_papyri.md"
    if not note_file.is_file():
        note_file.write_text(
            "---\n"
            "title: Corpus Architecture — greekbible.com, Logeion, GGSD & Papyri Hook\n"
            "scope: global\n"
            "witnesses: greekbible.com · UChicago Logeion · GGSD v0.0.7\n"
            "---\n"
            "# Offline Greek Corpus & Witness Architecture\n\n"
            "1. Primary Text & Punctuation Cadence: All 28 chapters of Matthew (1,068 verses) are "
            "loaded directly from https://greekbible.com/matthew/1..28, preserving exact printed "
            "punctuation (, · . ;), capitalization, breathings, and accents without editorial "
            "apparatus brackets.\n\n"
            "2. Lexical Witnesses: UChicago Logeion (LSJ, Abbott-Smith Manual Greek Lexicon of the NT, "
            "Middle Liddell, Autenrieth, Pape, Bailly) is cached offline by lemma in lexicon.sqlite.\n\n"
            "3. Geometric & Cadence Decoding: Per-verse GGSD runs from https://ggsd.fullmetalpacket.app "
            "are stored compressed in lexicon.sqlite and can be updated incrementally over Wi-Fi via "
            "Select -> 7. Sync Live GGSD.\n\n"
            "4. Attaching Papyri & Textual Research Notes: Place any .md or .json file into "
            "/var/lib/gpi-reader/notes/ with optional YAML header fields (title, scope e.g. "
            "'Matthew 4:10' or a Greek lemma, and witnesses e.g. 'P1, P45, P64/67'). Matching notes "
            "appear automatically inside that verse's Tab 3 inspection view as well as here.\n",
            encoding="utf-8",
        )
    store.sync_notes_dir()


def stage1_load_greekbible_matthew(store: ReaderStore) -> list[dict[str, object]]:
    """Fetch all 28 chapters of Matthew from greekbible.com + align MorphGNT POS."""
    morph_map = load_morphgnt_matthew_map()

    for leg in LEGACY_DOC_IDS:
        lp = store.texts_dir / f"{leg}.json"
        if lp.is_file():
            lp.unlink()

    all_mt_chapters: list[dict[str, object]] = []
    for ch in range(1, 29):
        doc_id = f"{ch:02d}_matthew_{ch:02d}"
        out_path = store.texts_dir / f"{doc_id}.json"
        if out_path.is_file():
            existing = json.loads(out_path.read_text(encoding="utf-8"))
            if existing.get("source_url") == f"https://greekbible.com/matthew/{ch}" and existing.get("verses"):
                all_mt_chapters.append(existing)
                print(f"  [Matthew {ch:02d} cached] {len(existing['verses'])} verses")
                continue

        url = f"https://greekbible.com/matthew/{ch}"
        html_text = ""
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "GadgetKoineReader/1.0"})
                with urllib.request.urlopen(req, timeout=35) as resp:
                    html_text = resp.read().decode("utf-8", errors="replace")
                break
            except Exception as exc:
                if attempt == 3:
                    raise
                print(f"  [Matthew {ch:02d} retry {attempt + 1}] {exc}", flush=True)
                time.sleep(2.0 * (attempt + 1))
        parsed_verses = parse_greekbible_chapter_html(html_text)

        chapter_verses: list[dict[str, object]] = []
        for vnum_str, gb_toks in parsed_verses:
            vs_int = int(vnum_str)
            m_toks = morph_map.get((ch, vs_int), [])
            aligned_tokens: list[dict[str, str]] = []
            same_len = len(m_toks) == len(gb_toks)

            for ti, gt in enumerate(gb_toks):
                surf = gt["surface"]
                word_clean = clean_greek_token(surf) or surf
                norm_form = grave_to_acute(word_clean.lower())
                lemma = gt["lemma"]
                parse = gt["parse"]
                if same_len:
                    pos = m_toks[ti]["pos"]
                    norm_form = m_toks[ti]["norm"]
                    if parse == "--------" and m_toks[ti]["parse"] != "--------":
                        parse = m_toks[ti]["parse"]
                else:
                    # Match by clean word near ti if possible
                    matched_m = None
                    for off in (0, -1, 1, -2, 2):
                        mi = ti + off
                        if 0 <= mi < len(m_toks) and m_toks[mi]["word"] == word_clean:
                            matched_m = m_toks[mi]
                            break
                    pos = matched_m["pos"] if matched_m else infer_pos(parse, lemma)
                    if matched_m:
                        norm_form = matched_m["norm"]

                aligned_tokens.append({
                    "pos": pos,
                    "parse": parse,
                    "surface": surf,
                    "word": word_clean,
                    "norm": norm_form,
                    "lemma": lemma,
                    "gloss_gb": gt["gloss_gb"],
                    "root_beta": gt["root_beta"],
                })

            chapter_verses.append({"ref": f"{ch}:{vs_int}", "tokens": aligned_tokens})

        doc_payload: dict[str, object] = {
            "doc_id": doc_id,
            "book_en": "Matthew",
            "chapter": ch,
            "title_en": f"Matthew {ch}",
            "subtitle_en": MATTHEW_SUBTITLES.get(ch, f"Gospel According to Matthew · Chapter {ch}"),
            "source_url": url,
            "verses": chapter_verses,
        }
        out_path.write_text(
            json.dumps(doc_payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        all_mt_chapters.append(doc_payload)
        n_tok = sum(len(v["tokens"]) for v in chapter_verses)  # type: ignore[index]
        print(f"  [Matthew {ch:02d} fetched] {len(chapter_verses)} verses, {n_tok} tokens <- {url}")
        time.sleep(0.35)

    # Verify Matthew 4:10 character-for-character
    mt4 = all_mt_chapters[3]
    v410 = next(v for v in mt4["verses"] if v["ref"] == "4:10")  # type: ignore[index]
    v410_str = " ".join(t["surface"] for t in v410["tokens"])  # type: ignore[index]
    assert v410_str == MATTHEW_4_10_GREEKBIBLE, f"Matthew 4:10 mismatch: {v410_str!r}"

    # Write 00_matthew_04_10 spotlight and non-Matthew chapters cleanly
    write_matthew_4_10_passages(store)
    for doc_id, fname, ch, title_en, sub_en, book_en in EXTRA_PASSAGES:
        ep = store.texts_dir / f"{doc_id}.json"
        if not ep.is_file():
            verses = extract_chapter(SBLGNT_DIR / fname, ch)
            ep.write_text(
                json.dumps(
                    {
                        "doc_id": doc_id,
                        "book_en": book_en,
                        "chapter": ch,
                        "title_en": title_en,
                        "subtitle_en": sub_en,
                        "verses": verses,
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                encoding="utf-8",
            )

    # Refresh manifest.json
    manifest_docs = []
    for did, title_en, _ in store.list_passages():
        pdoc = store.load_passage(did)
        if pdoc:
            tc = sum(len(v["tokens"]) for v in pdoc.verses)  # type: ignore[arg-type]
            manifest_docs.append({"doc_id": did, "title_en": title_en, "verses": len(pdoc.verses), "tokens": tc})
    store.manifest_path.write_text(
        json.dumps(
            {
                "version": "2026.12.10-matthew-full",
                "source": "https://greekbible.com/matthew/1..28",
                "ggsd_source": DEFAULT_GGSD_URL,
                "passages": manifest_docs,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return all_mt_chapters


def synthesize_verse_with_timestamps(
    verse_text: str,
    out_mp3: Path,
    api_key: str,
) -> tuple[list[dict[str, object]], list[dict[str, object]], float, int]:
    """Synthesize a full Greek verse on eleven_v3 (/with-timestamps) and return (clauses, words, dur_s, cost)."""
    norm = unicodedata.normalize("NFC", verse_text.strip())
    # Strip textual-critical square brackets [...] from TTS input so eleven_v3 doesn't treat them as audio tags
    tts_text = norm.replace("[", "").replace("]", "").strip()
    payload = {
        "text": tts_text,
        "model_id": "eleven_v3",
        "language_code": "el",
        "voice_settings": {"stability": 0.5},
    }
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVEN_VOICE_ID}/with-timestamps?output_format=mp3_44100_64"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    for attempt in range(4):
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                char_cost = int(resp.headers.get("character-cost") or 0)
                data = json.loads(resp.read().decode("utf-8"))
            audio_b64 = data.get("audio_base64") or ""
            mp3_bytes = base64.b64decode(audio_b64)
            if len(mp3_bytes) < 400:
                raise RuntimeError("Unexpectedly small MP3 from /with-timestamps")
            out_mp3.parent.mkdir(parents=True, exist_ok=True)
            tmp = out_mp3.with_suffix(".mp3.part")
            tmp.write_bytes(mp3_bytes)
            tmp.replace(out_mp3)

            align = data.get("alignment") or data.get("normalized_alignment") or {}
            chars = align.get("characters") or []
            starts = align.get("character_start_times_seconds") or []
            ends = align.get("character_end_times_seconds") or []
            clauses, words = build_clauses_from_alignment(norm, chars, starts, ends)
            dur_s = float(ends[-1]) if ends else round(len(mp3_bytes) / 8000.0, 2)
            return (clauses, words, dur_s, char_cost)
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(2.0 * (attempt + 1))
                continue
            detail = exc.read().decode("utf-8", errors="replace")[:200]
            raise RuntimeError(f"ElevenLabs HTTP {exc.code}: {detail}") from exc
        except Exception as exc:
            if attempt < 3:
                time.sleep(2.0 * (attempt + 1))
                continue
            raise RuntimeError(f"ElevenLabs verse error: {exc}") from exc
    raise RuntimeError("Unreachable")


def synthesize_word_v3(word_text: str, out_mp3: Path, api_key: str) -> int:
    """Synthesize a single Greek word/lemma on eleven_v3 (mp3_44100_64) and return character-cost."""
    norm = unicodedata.normalize("NFC", word_text.strip())
    tts_text = norm.replace("[", "").replace("]", "").strip() or norm
    payload = {
        "text": tts_text,
        "model_id": "eleven_v3",
        "language_code": "el",
        "voice_settings": {"stability": 0.5},
    }
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVEN_VOICE_ID}?output_format=mp3_44100_64"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    for attempt in range(4):
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                char_cost = int(resp.headers.get("character-cost") or 0)
                mp3_bytes = resp.read()
            if len(mp3_bytes) < 300:
                raise RuntimeError("Unexpectedly small word MP3")
            out_mp3.parent.mkdir(parents=True, exist_ok=True)
            tmp = out_mp3.with_suffix(".mp3.part")
            tmp.write_bytes(mp3_bytes)
            tmp.replace(out_mp3)
            return char_cost
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(2.0 * (attempt + 1))
                continue
            detail = exc.read().decode("utf-8", errors="replace")[:200]
            raise RuntimeError(f"ElevenLabs HTTP {exc.code}: {detail}") from exc
        except Exception as exc:
            if attempt < 3:
                time.sleep(2.0 * (attempt + 1))
                continue
            raise RuntimeError(f"ElevenLabs word error: {exc}") from exc
    raise RuntimeError("Unreachable")


def collect_matthew_inventory(
    chapters: list[dict[str, object]],
) -> tuple[list[tuple[str, str]], list[tuple[str, str]], list[str]]:
    """Return (verses [(ref, text)], unique_lemmas [(lemma, sample_word)], unique_spoken_words [form])."""
    verses: list[tuple[str, str]] = []
    lemma_to_sample: dict[str, str] = {}
    spoken_forms: dict[str, None] = {}

    for ch_doc in chapters:
        for v in ch_doc["verses"]:  # type: ignore[index]
            ref = f"Matthew {v['ref']}"
            toks = v["tokens"]
            v_text = unicodedata.normalize("NFC", " ".join(t["surface"] for t in toks))
            verses.append((ref, v_text))
            for t in toks:
                lem = clean_greek_token(t["lemma"])
                w_clean = clean_greek_token(t["word"])
                if lem and lem not in lemma_to_sample:
                    lemma_to_sample[lem] = w_clean or lem
                for cand in (w_clean.lower(), lem.lower(), lem):
                    cf = unicodedata.normalize("NFC", cand.strip())
                    if cf:
                        spoken_forms[cf] = None

    return (verses, list(lemma_to_sample.items()), list(spoken_forms.keys()))


def run_logeion_matthew(store: ReaderStore, lemmas: list[tuple[str, str]]) -> dict[str, int]:
    todo = [(lem, samp) for lem, samp in lemmas if not store.has_logeion_lemma(lem)]
    cached = len(lemmas) - len(todo)
    print(f"[Logeion] {len(lemmas)} unique Matthew lemmas: {cached} already cached, {len(todo)} to fetch", flush=True)
    fetched = 0
    errors = 0
    t0 = time.monotonic()
    for idx, (lem, samp) in enumerate(todo, start=1):
        try:
            entry = fetch_logeion_lemma(lem, surface_fallback=samp)
            store.upsert_logeion_lemma(entry, lemma_key=lem)
            fetched += 1
        except Exception as exc:
            errors += 1
            print(f"  [Logeion WARN] {lem}: {exc}", flush=True)
        if idx % 50 == 0 or idx == len(todo):
            elapsed = max(0.1, time.monotonic() - t0)
            rate = idx / elapsed
            eta_m = (len(todo) - idx) / max(0.05, rate) / 60.0
            print(
                f"  [Logeion] {idx}/{len(todo)} (+{cached} cached) · rate={rate:.2f}/s · ETA={eta_m:.1f}m",
                flush=True,
            )
    return {"total_lemmas": len(lemmas), "cached": cached, "fetched": fetched, "errors": errors}


def run_elevenlabs_matthew(
    store: ReaderStore,
    verses: list[tuple[str, str]],
    spoken_words: list[str],
    workers: int = 4,
    skip_words: bool = False,
) -> dict[str, int]:
    api_key = load_elevenlabs_api_key()
    db_lock = threading.Lock()
    quota_exhausted = threading.Event()
    stats = {
        "verses_cached": 0,
        "verses_synthesized": 0,
        "words_cached": 0,
        "words_synthesized": 0,
        "char_cost": 0,
        "errors": 0,
    }

    # 1. All 1,068 Full Verses via eleven_v3 /with-timestamps
    verse_todo: list[tuple[str, str, Path, str]] = []
    for ref, vtext in verses:
        digest = KoineAudioPlayer.clip_digest(vtext)
        mp3_path = store.audio_dir / f"{digest}.mp3"
        has_mp3 = mp3_path.is_file() and mp3_path.stat().st_size > 800
        has_align = store.lookup_audio_alignment(vtext) is not None
        if has_mp3 and has_align:
            stats["verses_cached"] += 1
        else:
            verse_todo.append((ref, vtext, mp3_path, digest))

    print(
        f"[ElevenLabs v3 Verses] {len(verses)} verses: {stats['verses_cached']} cached+aligned, "
        f"{len(verse_todo)} to synthesize ({workers} workers)",
        flush=True,
    )

    t0 = time.monotonic()
    if verse_todo:
        def _v_worker(item: tuple[str, str, Path, str]) -> tuple[str, str, str, list[dict[str, object]], list[dict[str, object]], float, int]:
            ref, vtext, mp3_path, digest = item
            if quota_exhausted.is_set():
                raise RuntimeError("Skipped after quota limit")
            clauses, words, dur_s, cost = synthesize_verse_with_timestamps(vtext, mp3_path, api_key)
            return (ref, vtext, digest, clauses, words, dur_s, cost)

        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futs = {pool.submit(_v_worker, it): it for it in verse_todo}
            for idx, fut in enumerate(as_completed(futs), start=1):
                ref, vtext, _, _ = futs[fut]
                try:
                    _, vt, dig, clauses, words, dur_s, cost = fut.result()
                    with db_lock:
                        store.upsert_audio_alignment(dig, vt, dur_s, clauses, words)
                        stats["verses_synthesized"] += 1
                        stats["char_cost"] += cost
                except Exception as exc:
                    msg = str(exc)
                    if "quota_exceeded" in msg.lower() or "HTTP 401" in msg or "HTTP 402" in msg:
                        quota_exhausted.set()
                        print(f"  [ElevenLabs QUOTA STOP at {ref}]: {msg}", flush=True)
                    with db_lock:
                        stats["errors"] += 1
                if idx % 50 == 0 or idx == len(verse_todo):
                    el = max(0.1, time.monotonic() - t0)
                    rate = idx / el
                    eta_m = (len(verse_todo) - idx) / max(0.05, rate) / 60.0
                    print(
                        f"  [ElevenLabs Verses] {idx}/{len(verse_todo)} · synth={stats['verses_synthesized']} "
                        f"· cost={stats['char_cost']} · ETA={eta_m:.1f}m",
                        flush=True,
                    )

    if skip_words or quota_exhausted.is_set():
        return stats

    # 2. All Unique Spoken Greek Words & Lemmas via eleven_v3
    word_todo: list[tuple[str, Path]] = []
    for w in spoken_words:
        digest = KoineAudioPlayer.clip_digest(w)
        mp3_path = store.audio_dir / f"{digest}.mp3"
        if mp3_path.is_file() and mp3_path.stat().st_size > 400:
            stats["words_cached"] += 1
        else:
            word_todo.append((w, mp3_path))

    print(
        f"[ElevenLabs v3 Words] {len(spoken_words)} unique spoken forms: {stats['words_cached']} cached, "
        f"{len(word_todo)} to synthesize ({workers} workers)",
        flush=True,
    )

    t1 = time.monotonic()
    if word_todo:
        def _w_worker(item: tuple[str, Path]) -> int:
            w, mp3_path = item
            if quota_exhausted.is_set():
                raise RuntimeError("Skipped after quota limit")
            return synthesize_word_v3(w, mp3_path, api_key)

        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futs = {pool.submit(_w_worker, it): it for it in word_todo}
            for idx, fut in enumerate(as_completed(futs), start=1):
                w, _ = futs[fut]
                try:
                    cost = fut.result()
                    with db_lock:
                        stats["words_synthesized"] += 1
                        stats["char_cost"] += cost
                except Exception as exc:
                    msg = str(exc)
                    if "quota_exceeded" in msg.lower() or "HTTP 401" in msg or "HTTP 402" in msg:
                        quota_exhausted.set()
                        print(f"  [ElevenLabs QUOTA STOP at word {w!r}]: {msg}", flush=True)
                    with db_lock:
                        stats["errors"] += 1
                if idx % 200 == 0 or idx == len(word_todo):
                    el = max(0.1, time.monotonic() - t1)
                    rate = idx / el
                    eta_m = (len(word_todo) - idx) / max(0.05, rate) / 60.0
                    print(
                        f"  [ElevenLabs Words] {idx}/{len(word_todo)} · synth={stats['words_synthesized']} "
                        f"· cost={stats['char_cost']} · ETA={eta_m:.1f}m",
                        flush=True,
                    )

    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description="Build Full Matthew Offline Package for GPi Case 2W")
    ap.add_argument("--data-dir", type=Path, default=HANDHELD_DIR / "seed_data")
    ap.add_argument("--ggsd-url", default=DEFAULT_GGSD_URL)
    ap.add_argument("--eleven-workers", type=int, default=4)
    ap.add_argument("--skip-ggsd", action="store_true")
    ap.add_argument("--skip-logeion", action="store_true")
    ap.add_argument("--skip-elevenlabs", action="store_true")
    ap.add_argument("--skip-word-audio", action="store_true")
    args = ap.parse_args()

    t_all = time.monotonic()
    store = ReaderStore(args.data_dir)
    ensure_morphgnt_lexemes_and_notes(store)

    print("=== Stage 1: Fetching Full Book of Matthew (1..28) from greekbible.com ===", flush=True)
    mt_chapters = stage1_load_greekbible_matthew(store)
    verses, unique_lemmas, spoken_words = collect_matthew_inventory(mt_chapters)
    print(
        f"Inventory: {len(mt_chapters)} chapters, {len(verses)} verses, "
        f"{len(unique_lemmas)} unique lemmas, {len(spoken_words)} unique spoken word/lemma forms.",
        flush=True,
    )

    if not args.skip_ggsd:
        print(f"\n=== Stage 2: Syncing GGSD Matthew Decodings from {args.ggsd_url} ===", flush=True)
        last_ggsd_print = [0]

        def _ggsd_prog(done: int, total: int, vref: str) -> None:
            if done - last_ggsd_print[0] >= 100 or done == total:
                last_ggsd_print[0] = done
                print(f"  [GGSD] {done}/{total} ({vref})", flush=True)

        gg_res = sync_ggsd_from_server(store, base_url=args.ggsd_url, workers=8, progress_cb=_ggsd_prog)
        gg_st = store.ggsd_stats()
        print(f"GGSD Sync Result: {gg_res} · DB totals: {gg_st}", flush=True)

    # Run Stage 3 (Logeion ~1 req/s) and Stage 4 (ElevenLabs v3) concurrently against separate APIs
    print("\n=== Stage 3 & 4: Parallel UChicago Logeion + ElevenLabs v3 Synthesis ===", flush=True)
    log_result: dict[str, int] = {}
    el_result: dict[str, int] = {}

    threads: list[threading.Thread] = []
    if not args.skip_logeion:
        def _t_log() -> None:
            log_result.update(run_logeion_matthew(store, unique_lemmas))
        t_l = threading.Thread(target=_t_log, name="logeion-worker")
        t_l.start()
        threads.append(t_l)

    if not args.skip_elevenlabs:
        def _t_el() -> None:
            el_result.update(
                run_elevenlabs_matthew(
                    store,
                    verses,
                    spoken_words,
                    workers=args.eleven_workers,
                    skip_words=args.skip_word_audio,
                )
            )
        t_e = threading.Thread(target=_t_el, name="elevenlabs-worker")
        t_e.start()
        threads.append(t_e)

    for t in threads:
        t.join()

    # Keep active bookmark on Matthew 1:1 (or 01_matthew_01) if none, or preserve 01_matthew_01
    store.save_bookmark("01_matthew_01", 0, 0)

    # Checkpoint WAL back into a single clean lexicon.sqlite file for atomic SD transfer
    import gc
    gc.collect()
    conn = sqlite3.connect(store.db_path, timeout=30.0)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("PRAGMA journal_mode = DELETE")
        conn.execute("PRAGMA optimize")
        conn.commit()
    finally:
        conn.close()

    elapsed_min = (time.monotonic() - t_all) / 60.0
    print("\n=== FULL MATTHEW BUILD COMPLETE ===", flush=True)
    print(f"Elapsed:   {elapsed_min:.2f} minutes", flush=True)
    print(f"GGSD:      {store.ggsd_stats()}", flush=True)
    print(f"Logeion:   {log_result}", flush=True)
    print(f"11Labs v3: {el_result}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

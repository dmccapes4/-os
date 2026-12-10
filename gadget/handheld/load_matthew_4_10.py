#!/usr/bin/env python3
"""Load Matthew 4:10 (greekbible.com text) with UChicago Logeion & ElevenLabs narration.

1. Writes texts/00_matthew_04_10.json and updates verse 4:10 inside texts/10_matthew_04.json
   to match https://greekbible.com/matthew/4/10 character-for-character (commas after
   Ἰησοῦς and γάρ, raised dot after Σατανᾶ, capital Ὕπαγε and Κύριον, no ⸀ brackets).
2. Fetches & caches UChicago Logeion parses, shortdefs, LSJ, Abbott-Smith NT, and
   Middle Liddell entries for every token and lemma of Matthew 4:10 into lexicon.sqlite.
3. Synthesizes ElevenLabs Matilda (XrExE9yKIg1WjnnlVkGX) MP3 narrations into audio/ for:
   - The full Matthew 4:10 verse (greekbible.com punctuation cadence)
   - Each of the 3 punctuation-cadence clauses
   - Every unique surface word and lemma in Matthew 4:10
   - Dedicated Matthew 4:10 Study Feed cards
4. Sets the active Koine Reader bookmark to 00_matthew_04_10.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time
import unicodedata
import urllib.error
import urllib.request

HANDHELD_DIR = Path(__file__).resolve().parent
READER_DIR = HANDHELD_DIR / "reader"
if str(READER_DIR) not in sys.path:
    sys.path.insert(0, str(READER_DIR))

from audio import KoineAudioPlayer  # noqa: E402
from logeion_sync import clean_greek_token, fetch_logeion  # noqa: E402
from sync_client import ReaderStore  # noqa: E402

ELEVEN_VOICE_ID = "XrExE9yKIg1WjnnlVkGX"  # Matilda
ELEVEN_ENV_CANDIDATES: tuple[Path, ...] = (
    Path("/home/lucifer-chains/dev/.env"),
    Path.home() / "dev" / ".env",
    Path.home() / ".env",
)

# Verified verbatim against https://greekbible.com/matthew/4/10 + MorphGNT 61-Mt-morphgnt.txt:1379-1396
MATTHEW_4_10_GREEKBIBLE = (
    "τότε λέγει αὐτῷ ὁ Ἰησοῦς, Ὕπαγε, Σατανᾶ· "
    "γέγραπται γάρ, Κύριον τὸν θεόν σου προσκυνήσεις καὶ αὐτῷ μόνῳ λατρεύσεις."
)

MATTHEW_4_10_CLAUSES: tuple[str, ...] = (
    "τότε λέγει αὐτῷ ὁ Ἰησοῦς,",
    "Ὕπαγε, Σατανᾶ·",
    "γέγραπται γάρ, Κύριον τὸν θεόν σου προσκυνήσεις καὶ αὐτῷ μόνῳ λατρεύσεις.",
    "Κύριον τὸν θεόν σου προσκυνήσεις καὶ αὐτῷ μόνῳ λατρεύσεις.",
)

# (pos, parse, surface_greekbible, word, norm, lemma)
MATTHEW_4_10_TOKENS: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("D-", "--------", "τότε", "τότε", "τότε", "τότε"),
    ("V-", "3PAI-S--", "λέγει", "λέγει", "λέγει", "λέγω"),
    ("RP", "----DSM-", "αὐτῷ", "αὐτῷ", "αὐτῷ", "αὐτός"),
    ("RA", "----NSM-", "ὁ", "ὁ", "ὁ", "ὁ"),
    ("N-", "----NSM-", "Ἰησοῦς,", "Ἰησοῦς", "Ἰησοῦς", "Ἰησοῦς"),
    ("V-", "2PAD-S--", "Ὕπαγε,", "Ὕπαγε", "ὕπαγε", "ὑπάγω"),
    ("N-", "----VSM-", "Σατανᾶ·", "Σατανᾶ", "Σατανᾶ", "Σατανᾶς"),
    ("V-", "3XPI-S--", "γέγραπται", "γέγραπται", "γέγραπται", "γράφω"),
    ("C-", "--------", "γάρ,", "γάρ", "γάρ", "γάρ"),
    ("N-", "----ASM-", "Κύριον", "Κύριον", "κύριον", "κύριος"),
    ("RA", "----ASM-", "τὸν", "τὸν", "τόν", "ὁ"),
    ("N-", "----ASM-", "θεόν", "θεόν", "θεόν", "θεός"),
    ("RP", "----GS--", "σου", "σου", "σου", "σύ"),
    ("V-", "2FAI-S--", "προσκυνήσεις", "προσκυνήσεις", "προσκυνήσεις", "προσκυνέω"),
    ("C-", "--------", "καὶ", "καὶ", "καί", "καί"),
    ("RP", "----DSM-", "αὐτῷ", "αὐτῷ", "αὐτῷ", "αὐτός"),
    ("A-", "----DSM-", "μόνῳ", "μόνῳ", "μόνῳ", "μόνος"),
    ("V-", "2FAI-S--", "λατρεύσεις.", "λατρεύσεις", "λατρεύσεις", "λατρεύω"),
)


def load_elevenlabs_api_key() -> str:
    for var in ("ELEVEN_LABS_API_KEY", "ELEVENLABS_API_KEY"):
        val = os.environ.get(var, "").strip()
        if val:
            return val
    for p in ELEVEN_ENV_CANDIDATES:
        if p.is_file():
            for raw in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                k, _, v = raw.strip().removeprefix("export ").partition("=")
                if k.strip() in ("ELEVEN_LABS_API_KEY", "ELEVENLABS_API_KEY"):
                    cleaned = v.strip().strip("\"'")
                    if cleaned:
                        return cleaned
    raise RuntimeError("ELEVEN_LABS_API_KEY / ELEVENLABS_API_KEY not found in env or ~/dev/.env")


def synthesize_mp3_elevenlabs(
    text: str,
    out_mp3: Path,
    api_key: str,
    greek_only: bool = True,
    speed: float = 0.88,
) -> Path:
    """Synthesize MP3 via ElevenLabs Matilda (cached idempotently on disk)."""
    if out_mp3.is_file() and out_mp3.stat().st_size > 800:
        return out_mp3

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    if greek_only and len(text.strip()) <= 16:
        # Short single Greek words: eleven_flash_v2_5 + language_code="el" guarantees Greek phonology
        payload: dict[str, object] = {
            "text": text,
            "model_id": "eleven_flash_v2_5",
            "language_code": "el",
            "voice_settings": {
                "stability": 0.62,
                "similarity_boost": 0.80,
                "speed": speed,
            },
        }
    else:
        payload = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.55,
                "similarity_boost": 0.78,
                "style": 0.12,
                "use_speaker_boost": True,
                "speed": speed,
            },
        }

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVEN_VOICE_ID}?output_format=mp3_44100_128"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    for attempt in range(3):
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
            with urllib.request.urlopen(req, timeout=75) as resp:
                audio_bytes = resp.read()
            if len(audio_bytes) < 400:
                raise RuntimeError("ElevenLabs returned unexpectedly small audio payload")
            tmp = out_mp3.with_suffix(".mp3.part")
            tmp.write_bytes(audio_bytes)
            tmp.replace(out_mp3)
            return out_mp3
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 502, 503) and attempt < 2:
                time.sleep(2.0 * (attempt + 1))
                continue
            detail = exc.read().decode("utf-8", errors="replace")[:180]
            raise RuntimeError(f"ElevenLabs HTTP {exc.code}: {detail}") from exc
    raise RuntimeError("ElevenLabs synthesis failed after retries")


def build_token_dicts() -> list[dict[str, str]]:
    return [
        {
            "pos": pos,
            "parse": parse,
            "surface": unicodedata.normalize("NFC", surface),
            "word": unicodedata.normalize("NFC", word),
            "norm": unicodedata.normalize("NFC", norm),
            "lemma": unicodedata.normalize("NFC", lemma),
        }
        for pos, parse, surface, word, norm, lemma in MATTHEW_4_10_TOKENS
    ]


def write_matthew_4_10_passages(store: ReaderStore) -> None:
    toks = build_token_dicts()
    verse_str = " ".join(t["surface"] for t in toks)
    assert verse_str == unicodedata.normalize("NFC", MATTHEW_4_10_GREEKBIBLE), (
        f"Mismatch with greekbible.com: {verse_str!r}"
    )

    doc_410 = {
        "doc_id": "00_matthew_04_10",
        "title_en": "Matthew 4:10",
        "subtitle_en": "greekbible.com · Logeion + ElevenLabs Narration",
        "source_url": "https://greekbible.com/matthew/4/10",
        "verses": [{"ref": "4:10", "tokens": toks}],
    }
    (store.texts_dir / "00_matthew_04_10.json").write_text(
        json.dumps(doc_410, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    # Also update verse 4:10 inside 10_matthew_04.json so full-chapter reading matches greekbible.com
    mt4_path = store.texts_dir / "10_matthew_04.json"
    if mt4_path.is_file():
        mt4 = json.loads(mt4_path.read_text(encoding="utf-8"))
        for v in mt4.get("verses", []):
            if str(v.get("ref")) == "4:10":
                v["tokens"] = toks
        mt4_path.write_text(
            json.dumps(mt4, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    # Update manifest.json if present
    if store.manifest_path.is_file():
        manifest = json.loads(store.manifest_path.read_text(encoding="utf-8"))
        passages = [
            p for p in manifest.get("passages", [])
            if isinstance(p, dict) and p.get("doc_id") != "00_matthew_04_10"
        ]
        passages.insert(
            0,
            {"doc_id": "00_matthew_04_10", "title_en": "Matthew 4:10", "verses": 1, "tokens": len(toks)},
        )
        manifest["passages"] = passages
        manifest["version"] = "2026.12.10"
        store.manifest_path.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )


def populate_logeion_for_matthew_4_10(store: ReaderStore) -> int:
    seen_pairs: list[tuple[str, str]] = []
    for _, _, _, word, norm, lemma in MATTHEW_4_10_TOKENS:
        pair = (clean_greek_token(word), clean_greek_token(lemma))
        if pair not in seen_pairs:
            seen_pairs.append(pair)

    count = 0
    for word, lemma in seen_pairs:
        existing = store.lookup_logeion(word, lemma)
        if existing and (existing.get("dictionaries") or existing.get("shortdefs") or existing.get("parses")):
            # Ensure surface/word/lemma keys all resolve
            store.upsert_logeion(existing, extra_keys=[word, lemma])
            count += 1
            print(f"  [Logeion cached] {word} -> {existing.get('lemma')} ({len(existing.get('dictionaries', []))} dicts)")
            continue

        entry = fetch_logeion(word, hint_lemma=lemma)
        store.upsert_logeion(entry, extra_keys=[word, lemma])
        dnames = [d["dictionary"] for d in entry.get("dictionaries", []) if isinstance(d, dict)]
        print(f"  [Logeion fetched] {word} ({lemma}) -> {dnames}")
        count += 1
    return count


def populate_elevenlabs_for_matthew_4_10(store: ReaderStore) -> int:
    api_key = load_elevenlabs_api_key()
    generated = 0

    def _ensure_clip(greek_phrase: str, greek_only: bool = True, speed: float = 0.88) -> Path:
        nonlocal generated
        norm = unicodedata.normalize("NFC", greek_phrase.strip())
        digest = KoineAudioPlayer.clip_digest(norm)
        out_mp3 = store.audio_dir / f"{digest}.mp3"
        was_cached = out_mp3.is_file() and out_mp3.stat().st_size > 800
        synthesize_mp3_elevenlabs(norm, out_mp3, api_key=api_key, greek_only=greek_only, speed=speed)
        # Also strip trailing punctuation digest if phrase has punctuation so both lookups hit the same MP3
        stripped = unicodedata.normalize("NFC", norm.strip(".,;·!?'\"()[]«»⸀⸁⸂⸃"))
        if stripped and stripped != norm:
            alt_mp3 = store.audio_dir / f"{KoineAudioPlayer.clip_digest(stripped)}.mp3"
            if not alt_mp3.is_file():
                alt_mp3.write_bytes(out_mp3.read_bytes())
        status = "cached" if was_cached else "synthesized"
        print(f"  [ElevenLabs {status}] {out_mp3.name} ({out_mp3.stat().st_size // 1024} KB) <- {norm[:52]}")
        generated += 1
        return out_mp3

    # 1. Full Matthew 4:10 verse narration (greekbible.com text)
    _ensure_clip(MATTHEW_4_10_GREEKBIBLE, greek_only=False, speed=0.88)

    # 2. Punctuation-cadence clauses
    for clause in MATTHEW_4_10_CLAUSES:
        _ensure_clip(clause, greek_only=False, speed=0.88)

    # 3. Every unique word and lemma in Matthew 4:10
    forms: list[str] = []
    for _, _, _, word, norm, lemma in MATTHEW_4_10_TOKENS:
        for f in (word, norm, lemma):
            nf = unicodedata.normalize("NFC", f.strip())
            if nf and nf not in forms:
                forms.append(nf)
    for form in forms:
        _ensure_clip(form, greek_only=True, speed=0.86)

    # 4. Seed Matthew 4:10 Study Feed cards (ordered so Matthew 4:10 Verse card is on top)
    study_entries = [
        (
            "WORD · Matthew 4:10",
            "προσκυνήσεις · λατρεύσεις",
            "προσκυνέω & λατρεύω — 2nd Sg Future Active Indicative",
            "Κύριον τὸν θεόν σου προσκυνήσεις καὶ αὐτῷ μόνῳ λατρεύσεις.",
            "Quoted after γέγραπται γάρ, pairing accusative object Κύριον τὸν θεόν σου with dative αὐτῷ μόνῳ.",
            "Κύριον τὸν θεόν σου προσκυνήσεις καὶ αὐτῷ μόνῳ λατρεύσεις.",
        ),
        (
            "WORD · Matthew 4:10",
            "Σατανᾶ· (Σατανᾶς, ὁ)",
            "Σατανᾶ — Vocative Singular Masculine (followed by raised dot ·)",
            "Ὕπαγε, Σατανᾶ· — Logeion Abbott-Smith NT: adversary.",
            "Circumflex on final long alpha (-ᾶ) in Vocative Singular, closed by ano teleia (·) before γέγραπται γάρ,.",
            "Ὕπαγε, Σατανᾶ·",
        ),
        (
            "WORD · Matthew 4:10",
            "Ὕπαγε, (ὑπάγω)",
            "Ὕπαγε — 2nd Sg Present Active Imperative (Logeion LSJ & Abbott-Smith)",
            "LSJ A. trans.: lead or bring under (ὕπαγε ζυγὸν); B. intr.: go away, withdraw.",
            "Initial rough + acute on capital upsilon (Ὕ) in greekbible.com: τότε λέγει αὐτῷ ὁ Ἰησοῦς, Ὕπαγε, Σατανᾶ·",
            "Ὕπαγε",
        ),
        (
            "VERSE · Matthew 4:10",
            "τότε λέγει αὐτῷ ὁ Ἰησοῦς, Ὕπαγε, Σατανᾶ·",
            "Matthew 4:10 (greekbible.com · ElevenLabs Matilda Narration)",
            "γέγραπται γάρ, Κύριον τὸν θεόν σου προσκυνήσεις καὶ αὐτῷ μόνῳ λατρεύσεις.",
            "Press A or Start to hear the full Matthew 4:10 ElevenLabs narration; open in Reader for word-by-word Logeion LSJ & Abbott-Smith inspection.",
            MATTHEW_4_10_GREEKBIBLE,
        ),
    ]
    for kind, greek, title, cue, detail, speak in study_entries:
        store.save_study_card(kind=kind, greek=greek, title=title, cue=cue, detail=detail, speak=speak)

    return generated


def main() -> int:
    ap = argparse.ArgumentParser(description="Populate Matthew 4:10 + Logeion + ElevenLabs into ReaderStore")
    ap.add_argument(
        "--data-dir",
        type=Path,
        default=HANDHELD_DIR / "seed_data",
        help="Target gpi-reader data directory (default: gadget/handheld/seed_data)",
    )
    ap.add_argument(
        "--cursor",
        type=int,
        default=0,
        help="Initial cursor token index in 00_matthew_04_10 (0 = τότε, 5 = Ὕπαγε,)",
    )
    args = ap.parse_args()

    store = ReaderStore(args.data_dir)
    print(f"1. Writing Matthew 4:10 (greekbible.com) into {store.texts_dir} ...")
    write_matthew_4_10_passages(store)

    print("2. Fetching & caching UChicago Logeion entries ...")
    log_n = populate_logeion_for_matthew_4_10(store)

    print("3. Synthesizing ElevenLabs Matilda narrations ...")
    aud_n = populate_elevenlabs_for_matthew_4_10(store)

    store.save_bookmark("00_matthew_04_10", 0, args.cursor)
    print(f"Done: Matthew 4:10 ready ({log_n} Logeion forms, {aud_n} ElevenLabs clips, bookmarked at token {args.cursor}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

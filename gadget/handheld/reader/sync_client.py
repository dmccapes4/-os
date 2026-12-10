"""Local SQLite/JSON store and HTTPS/GGSD sync for /var/lib/gpi-reader/."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tarfile
import tempfile
import unicodedata
import zlib

from morphology import DEFAULT_STUDY_CARDS


@dataclass
class TokenEntry:
    verse: str
    pos: str
    parse: str
    surface: str
    word: str
    norm: str
    lemma: str
    gloss_gb: str = ""
    root_beta: str = ""


@dataclass
class PassageDoc:
    doc_id: str
    title_en: str
    subtitle_en: str
    verses: list[dict[str, object]]  # [{"ref": "1:1", "tokens": [TokenEntry, ...]}]
    book_en: str = ""
    chapter: int = 0
    source_url: str = ""


def build_clauses_from_alignment(
    greek_text: str,
    characters: list[str],
    starts: list[float],
    ends: list[float],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Compute exact clause and word start/end timestamps from ElevenLabs character alignment."""
    n = min(len(characters), len(starts), len(ends))
    if n == 0:
        return ([], [])

    clauses: list[dict[str, object]] = []
    words: list[dict[str, object]] = []

    c_chars: list[str] = []
    c_start: float | None = None
    c_end: float = 0.0

    w_chars: list[str] = []
    w_start: float | None = None
    w_end: float = 0.0

    cadence_marks = {",", "·", "·", ".", ";", "!", "?"}

    for i in range(n):
        ch = str(characters[i])
        st = float(starts[i])
        en = float(ends[i])

        if not ch.isspace():
            if c_start is None:
                c_start = st
            c_end = max(c_end, en)
            c_chars.append(ch)

            if w_start is None:
                w_start = st
            w_end = max(w_end, en)
            w_chars.append(ch)
        else:
            if c_chars:
                c_chars.append(" ")
            if w_chars and w_start is not None:
                surf = unicodedata.normalize("NFC", "".join(w_chars).strip())
                if surf:
                    words.append({
                        "index": len(words),
                        "surface": surf,
                        "start_s": round(w_start, 3),
                        "end_s": round(w_end, 3),
                    })
                w_chars = []
                w_start = None

        if ch in cadence_marks and c_chars and c_start is not None:
            ctext = unicodedata.normalize("NFC", "".join(c_chars).strip())
            if ctext:
                clauses.append({
                    "index": len(clauses),
                    "mark": ch,
                    "text": ctext,
                    "start_s": round(c_start, 3),
                    "end_s": round(c_end, 3),
                })
            c_chars = []
            c_start = None

    if w_chars and w_start is not None:
        surf = unicodedata.normalize("NFC", "".join(w_chars).strip())
        if surf:
            words.append({
                "index": len(words),
                "surface": surf,
                "start_s": round(w_start, 3),
                "end_s": round(w_end, 3),
            })

    if c_chars and c_start is not None:
        ctext = unicodedata.normalize("NFC", "".join(c_chars).strip())
        if ctext:
            clauses.append({
                "index": len(clauses),
                "mark": ctext[-1] if ctext[-1] in cadence_marks else "",
                "text": ctext,
                "start_s": round(c_start, 3),
                "end_s": round(c_end, 3),
            })

    return (clauses, words)


class ReaderStore:
    """Manages texts/, audio/, notes/, lexicon.sqlite, manifest.json, GGSD, and Logeion."""

    def __init__(self, root_dir: Path | None = None) -> None:
        if root_dir is None:
            env_dir = os.environ.get("GPI_READER_DIR", "/var/lib/gpi-reader")
            cand = Path(env_dir)
            if not cand.exists():
                fallback = Path(__file__).resolve().parents[1] / "seed_data"
                cand = fallback if fallback.exists() else cand
            root_dir = cand
        self.root_dir = root_dir
        self.texts_dir = self.root_dir / "texts"
        self.audio_dir = self.root_dir / "audio"
        self.notes_dir = self.root_dir / "notes"
        self.db_path = self.root_dir / "lexicon.sqlite"
        self.manifest_path = self.root_dir / "manifest.json"
        self._ensure_dirs_and_tables()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.execute("PRAGMA busy_timeout = 30000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _ensure_dirs_and_tables(self) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.texts_dir.mkdir(parents=True, exist_ok=True)
        self.audio_dir.mkdir(parents=True, exist_ok=True)
        self.notes_dir.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS lexemes (
                    lemma TEXT PRIMARY KEY,
                    lemma_plain TEXT NOT NULL,
                    pos TEXT NOT NULL DEFAULT '',
                    gloss TEXT NOT NULL DEFAULT '',
                    full_citation TEXT NOT NULL DEFAULT '',
                    danker_entry TEXT NOT NULL DEFAULT '',
                    dodson_entry TEXT NOT NULL DEFAULT '',
                    strongs TEXT NOT NULL DEFAULT '',
                    morphcat TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_lexemes_plain ON lexemes(lemma_plain)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS study_feed (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL,
                    greek TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    cue TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    speak TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS logeion_entries (
                    lookup_key TEXT PRIMARY KEY,
                    word TEXT NOT NULL,
                    lemma TEXT NOT NULL,
                    url TEXT NOT NULL DEFAULT '',
                    parses_json TEXT NOT NULL DEFAULT '[]',
                    shortdefs_json TEXT NOT NULL DEFAULT '[]',
                    dictionaries_json TEXT NOT NULL DEFAULT '[]',
                    retrieved_at TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS logeion_lemmas (
                    lemma TEXT PRIMARY KEY,
                    lemma_plain TEXT NOT NULL DEFAULT '',
                    url TEXT NOT NULL DEFAULT '',
                    shortdefs_json TEXT NOT NULL DEFAULT '[]',
                    dictionaries_zlib BLOB NOT NULL DEFAULT X'',
                    retrieved_at TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_logeion_lemmas_plain ON logeion_lemmas(lemma_plain)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ggsd_verses (
                    verse_ref TEXT PRIMARY KEY,
                    book TEXT NOT NULL DEFAULT 'Matthew',
                    chapter INTEGER NOT NULL DEFAULT 0,
                    verse INTEGER NOT NULL DEFAULT 0,
                    run_slug TEXT NOT NULL,
                    driver_version TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT '',
                    is_complete INTEGER NOT NULL DEFAULT 0,
                    word_count INTEGER NOT NULL DEFAULT 0,
                    gates_count INTEGER NOT NULL DEFAULT 0,
                    finished_label TEXT NOT NULL DEFAULT '',
                    decoding_zlib BLOB NOT NULL,
                    report_zlib BLOB NOT NULL DEFAULT X'',
                    synced_at TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ggsd_ch_vs ON ggsd_verses(book, chapter, verse)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audio_alignments (
                    clip_digest TEXT PRIMARY KEY,
                    greek_text TEXT NOT NULL,
                    duration_s REAL NOT NULL DEFAULT 0.0,
                    clauses_json TEXT NOT NULL DEFAULT '[]',
                    words_json TEXT NOT NULL DEFAULT '[]'
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS research_notes (
                    slug TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    scope TEXT NOT NULL DEFAULT 'global',
                    witnesses TEXT NOT NULL DEFAULT '',
                    body TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT ''
                )
                """
            )
            cur = conn.execute("SELECT COUNT(*) FROM study_feed")
            if (cur.fetchone() or (0,))[0] == 0:
                for card in DEFAULT_STUDY_CARDS:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO study_feed (kind, greek, title, cue, detail, speak)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            card["kind"],
                            card["greek"],
                            card["title"],
                            card["cue"],
                            card["detail"],
                            card["speak"],
                        ),
                    )
            conn.commit()
        self.sync_notes_dir()

    @staticmethod
    def strip_accents(s: str) -> str:
        return "".join(
            ch for ch in unicodedata.normalize("NFD", s.lower())
            if unicodedata.category(ch) != "Mn" and ch.isalpha()
        )

    def list_passages(self) -> list[tuple[str, str, str]]:
        """Return sorted [(doc_id, title_en, subtitle_en), ...]."""
        out: list[tuple[str, str, str]] = []
        for p in sorted(self.texts_dir.glob("*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                out.append((p.stem, d.get("title_en", p.stem), d.get("subtitle_en", "")))
            except Exception:
                continue
        return out

    def load_passage(self, doc_id: str) -> PassageDoc | None:
        p = self.texts_dir / f"{doc_id}.json"
        if not p.is_file():
            return None
        d = json.loads(p.read_text(encoding="utf-8"))
        book_en = str(d.get("book_en") or "")
        chapter = int(d.get("chapter") or 0)
        if not book_en:
            m = re.match(r"^([1-3]?\s*[A-Za-z]+)\s+(\d+)", str(d.get("title_en") or ""))
            if m:
                book_en = m.group(1).strip()
                if not chapter:
                    chapter = int(m.group(2))
        verses: list[dict[str, object]] = []
        for v in d.get("verses", []):
            toks = [
                TokenEntry(
                    verse=str(v["ref"]),
                    pos=str(t.get("pos") or "--"),
                    parse=str(t.get("parse") or "--------"),
                    surface=unicodedata.normalize("NFC", str(t["surface"])),
                    word=unicodedata.normalize("NFC", str(t["word"])),
                    norm=unicodedata.normalize("NFC", str(t["norm"])),
                    lemma=unicodedata.normalize("NFC", str(t["lemma"])),
                    gloss_gb=str(t.get("gloss_gb") or ""),
                    root_beta=str(t.get("root_beta") or ""),
                )
                for t in v.get("tokens", [])
            ]
            verses.append({"ref": str(v["ref"]), "tokens": toks})
        return PassageDoc(
            doc_id=doc_id,
            title_en=str(d.get("title_en", doc_id)),
            subtitle_en=str(d.get("subtitle_en", "")),
            verses=verses,
            book_en=book_en,
            chapter=chapter,
            source_url=str(d.get("source_url") or ""),
        )

    def lookup_lemma(self, lemma: str) -> dict[str, str] | None:
        norm = unicodedata.normalize("NFC", lemma.strip())
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM lexemes WHERE lemma = ?", (norm,)).fetchone()
            if row is None:
                plain = self.strip_accents(norm)
                row = conn.execute(
                    "SELECT * FROM lexemes WHERE lemma_plain = ? LIMIT 1", (plain,)
                ).fetchone()
            return dict(row) if row is not None else None

    # ------------------------- Logeion (Normalized + Form Aliases) -------------------------

    def upsert_logeion_lemma(self, entry: dict[str, object], lemma_key: str = "") -> None:
        lemma = unicodedata.normalize("NFC", str(lemma_key or entry.get("lemma") or entry.get("word") or "").strip())
        if not lemma:
            return
        url = str(entry.get("url") or "")
        shortdefs_json = json.dumps(entry.get("shortdefs") or [], ensure_ascii=False)
        dicos_raw = json.dumps(entry.get("dictionaries") or [], ensure_ascii=False).encode("utf-8")
        dicos_zlib = zlib.compress(dicos_raw, level=6)
        retrieved_at = str(entry.get("retrieved_at") or "")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO logeion_lemmas
                    (lemma, lemma_plain, url, shortdefs_json, dictionaries_zlib, retrieved_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (lemma, self.strip_accents(lemma), url, shortdefs_json, dicos_zlib, retrieved_at),
            )
            conn.commit()

    def has_logeion_lemma(self, lemma: str) -> bool:
        norm = unicodedata.normalize("NFC", lemma.strip())
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM logeion_lemmas WHERE lemma = ? LIMIT 1", (norm,)
            ).fetchone()
            if row is not None:
                return True
            row2 = conn.execute(
                "SELECT 1 FROM logeion_entries WHERE lookup_key = ? AND dictionaries_json != '[]' LIMIT 1",
                (norm,),
            ).fetchone()
            return row2 is not None

    def upsert_logeion(self, entry: dict[str, object], extra_keys: list[str] | None = None) -> None:
        word = unicodedata.normalize("NFC", str(entry.get("word") or "").strip())
        lemma = unicodedata.normalize("NFC", str(entry.get("lemma") or word).strip())
        url = str(entry.get("url") or "")
        parses_json = json.dumps(entry.get("parses") or [], ensure_ascii=False)
        shortdefs_json = json.dumps(entry.get("shortdefs") or [], ensure_ascii=False)
        dictionaries = entry.get("dictionaries") or []
        retrieved_at = str(entry.get("retrieved_at") or "")

        if lemma and (dictionaries or entry.get("shortdefs")):
            self.upsert_logeion_lemma(entry, lemma_key=lemma)

        # Store lightweight alias rows in logeion_entries (pointing to logeion_lemmas for heavy dicos)
        keys = list(dict.fromkeys(
            unicodedata.normalize("NFC", k.strip())
            for k in [word, lemma, *(extra_keys or [])]
            if k and k.strip()
        ))
        with self._connect() as conn:
            for k in keys:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO logeion_entries
                        (lookup_key, word, lemma, url, parses_json, shortdefs_json, dictionaries_json, retrieved_at)
                    VALUES (?, ?, ?, ?, ?, ?, '[]', ?)
                    """,
                    (k, word, lemma, url, parses_json, shortdefs_json, retrieved_at),
                )
            conn.commit()

    def lookup_logeion(self, word: str, lemma: str = "") -> dict[str, object] | None:
        from logeion_sync import clean_greek_token, grave_to_acute

        cw = clean_greek_token(word)
        cl = clean_greek_token(lemma)
        candidates = list(dict.fromkeys(
            k for k in (cw, grave_to_acute(cw), cl, grave_to_acute(cl), cw.lower(), cl.lower()) if k
        ))
        entry_out: dict[str, object] | None = None
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            for cand in candidates:
                row = conn.execute(
                    "SELECT * FROM logeion_entries WHERE lookup_key = ?", (cand,)
                ).fetchone()
                if row is not None:
                    dicos = json.loads(row["dictionaries_json"] or "[]")
                    entry_out = {
                        "word": str(row["word"]),
                        "lemma": str(row["lemma"]),
                        "url": str(row["url"]),
                        "retrieved_at": str(row["retrieved_at"]),
                        "parses": json.loads(row["parses_json"] or "[]"),
                        "shortdefs": json.loads(row["shortdefs_json"] or "[]"),
                        "dictionaries": dicos,
                    }
                    break

            lem_candidates = list(dict.fromkeys(
                k for k in (
                    str(entry_out["lemma"]) if entry_out else "",
                    cl,
                    grave_to_acute(cl),
                    cw,
                    grave_to_acute(cw),
                )
                if k
            ))
            lrow = None
            for lcand in lem_candidates:
                lrow = conn.execute(
                    "SELECT * FROM logeion_lemmas WHERE lemma = ?", (lcand,)
                ).fetchone()
                if lrow is not None:
                    break
            if lrow is None and cl:
                lrow = conn.execute(
                    "SELECT * FROM logeion_lemmas WHERE lemma_plain = ? LIMIT 1",
                    (self.strip_accents(cl),),
                ).fetchone()

            if lrow is not None:
                raw_blob = bytes(lrow["dictionaries_zlib"] or b"")
                dicos_lem = (
                    json.loads(zlib.decompress(raw_blob).decode("utf-8"))
                    if raw_blob
                    else []
                )
                sdefs_lem = json.loads(lrow["shortdefs_json"] or "[]")
                if entry_out is None:
                    entry_out = {
                        "word": cw or str(lrow["lemma"]),
                        "lemma": str(lrow["lemma"]),
                        "url": str(lrow["url"]),
                        "retrieved_at": str(lrow["retrieved_at"]),
                        "parses": [],
                        "shortdefs": sdefs_lem,
                        "dictionaries": dicos_lem,
                    }
                else:
                    if not entry_out.get("dictionaries") and dicos_lem:
                        entry_out["dictionaries"] = dicos_lem
                    if not entry_out.get("shortdefs") and sdefs_lem:
                        entry_out["shortdefs"] = sdefs_lem
                    if not entry_out.get("url") and lrow["url"]:
                        entry_out["url"] = str(lrow["url"])
        return entry_out

    def fetch_and_cache_logeion(self, word: str, lemma: str = "") -> dict[str, object]:
        from logeion_sync import clean_greek_token, fetch_logeion

        entry = fetch_logeion(word, hint_lemma=lemma)
        self.upsert_logeion(entry, extra_keys=[clean_greek_token(word), clean_greek_token(lemma)])
        return entry

    # ------------------------- GGSD Verse Decodings & Reports -------------------------

    def upsert_ggsd_verse(
        self,
        verse_ref: str,
        run_slug: str,
        driver_version: str,
        status: str,
        is_complete: int,
        word_count: int,
        gates_count: int,
        finished_label: str,
        decoding: dict[str, object],
        report_md: str = "",
        synced_at: str = "",
    ) -> None:
        from ggsd_sync import parse_verse_ref

        book, ch, vs = parse_verse_ref(verse_ref)
        dec_zlib = zlib.compress(
            json.dumps(decoding, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
            level=6,
        )
        rep_zlib = zlib.compress(report_md.encode("utf-8"), level=6) if report_md else b""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO ggsd_verses
                    (verse_ref, book, chapter, verse, run_slug, driver_version, status,
                     is_complete, word_count, gates_count, finished_label, decoding_zlib, report_zlib, synced_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    verse_ref.strip(),
                    book,
                    ch,
                    vs,
                    run_slug,
                    driver_version,
                    status,
                    int(bool(is_complete)),
                    int(word_count),
                    int(gates_count),
                    finished_label,
                    dec_zlib,
                    rep_zlib,
                    synced_at,
                ),
            )
            conn.commit()

    def ggsd_index(self) -> dict[str, tuple[int, str, str]]:
        """Return {verse_ref: (is_complete, driver_version, run_slug)} for fast delta sync."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT verse_ref, is_complete, driver_version, run_slug FROM ggsd_verses"
            ).fetchall()
            return {str(r[0]): (int(r[1]), str(r[2]), str(r[3])) for r in rows}

    def ggsd_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            total = (conn.execute("SELECT COUNT(*) FROM ggsd_verses").fetchone() or (0,))[0]
            comp = (conn.execute("SELECT COUNT(*) FROM ggsd_verses WHERE is_complete = 1").fetchone() or (0,))[0]
            return {"total": int(total), "complete": int(comp), "partial": int(total - comp)}

    def lookup_ggsd_verse(self, verse_ref: str, include_report: bool = False) -> dict[str, object] | None:
        vref = verse_ref.strip()
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM ggsd_verses WHERE verse_ref = ?", (vref,)
            ).fetchone()
            if row is None:
                return None
            dec = json.loads(zlib.decompress(bytes(row["decoding_zlib"])).decode("utf-8"))
            rep = ""
            if include_report and row["report_zlib"]:
                rep = zlib.decompress(bytes(row["report_zlib"])).decode("utf-8")
            return {
                "verse_ref": str(row["verse_ref"]),
                "run_slug": str(row["run_slug"]),
                "driver_version": str(row["driver_version"]),
                "status": str(row["status"]),
                "is_complete": bool(row["is_complete"]),
                "word_count": int(row["word_count"]),
                "gates_count": int(row["gates_count"]),
                "finished_label": str(row["finished_label"]),
                "decoding": dec,
                "report_md": rep,
            }

    def lookup_ggsd_word(
        self,
        verse_ref: str,
        tok_in_verse: int,
        word_clean: str = "",
    ) -> tuple[dict[str, object] | None, dict[str, object] | None]:
        """Return (verse_ggsd_wrapper, matching_word_dict) for a specific token in a verse."""
        v_wrap = self.lookup_ggsd_verse(verse_ref, include_report=False)
        if v_wrap is None:
            return (None, None)
        dec = v_wrap.get("decoding")
        if not isinstance(dec, dict):
            return (v_wrap, None)
        words = dec.get("words")
        if not isinstance(words, list) or not words:
            return (v_wrap, None)

        if 0 <= tok_in_verse < len(words) and isinstance(words[tok_in_verse], dict):
            cand = words[tok_in_verse]
            if not word_clean or str(cand.get("surface") or "") == word_clean:
                return (v_wrap, cand)

        if word_clean:
            for w in words:
                if isinstance(w, dict) and str(w.get("surface") or "") == word_clean:
                    return (v_wrap, w)
        if 0 <= tok_in_verse < len(words) and isinstance(words[tok_in_verse], dict):
            return (v_wrap, words[tok_in_verse])
        return (v_wrap, None)

    # ------------------------- Audio Timestamp Alignments -------------------------

    def upsert_audio_alignment(
        self,
        clip_digest: str,
        greek_text: str,
        duration_s: float,
        clauses: list[dict[str, object]],
        words: list[dict[str, object]],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO audio_alignments
                    (clip_digest, greek_text, duration_s, clauses_json, words_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    clip_digest,
                    unicodedata.normalize("NFC", greek_text.strip()),
                    float(duration_s),
                    json.dumps(clauses, ensure_ascii=False),
                    json.dumps(words, ensure_ascii=False),
                ),
            )
            conn.commit()

    def lookup_audio_alignment(self, greek_text: str) -> dict[str, object] | None:
        from audio import KoineAudioPlayer

        digest = KoineAudioPlayer.clip_digest(greek_text)
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM audio_alignments WHERE clip_digest = ?", (digest,)
            ).fetchone()
            if row is None:
                return None
            return {
                "clip_digest": str(row["clip_digest"]),
                "greek_text": str(row["greek_text"]),
                "duration_s": float(row["duration_s"]),
                "clauses": json.loads(row["clauses_json"] or "[]"),
                "words": json.loads(row["words_json"] or "[]"),
            }

    # ------------------------- Research & Papyri Notes -------------------------

    def upsert_research_note(
        self,
        slug: str,
        title: str,
        body: str,
        scope: str = "global",
        witnesses: str = "",
        updated_at: str = "",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO research_notes (slug, title, scope, witnesses, body, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (slug.strip(), title.strip(), scope.strip() or "global", witnesses.strip(), body.strip(), updated_at),
            )
            conn.commit()

    def sync_notes_dir(self) -> int:
        """Import any Markdown (.md) or JSON (.json) files placed in notes/."""
        if not self.notes_dir.is_dir():
            return 0
        imported = 0
        for p in sorted(self.notes_dir.glob("*")):
            if p.suffix.lower() == ".json":
                try:
                    d = json.loads(p.read_text(encoding="utf-8"))
                    self.upsert_research_note(
                        slug=str(d.get("slug") or p.stem),
                        title=str(d.get("title") or p.stem),
                        body=str(d.get("body") or ""),
                        scope=str(d.get("scope") or "global"),
                        witnesses=str(d.get("witnesses") or ""),
                    )
                    imported += 1
                except Exception:
                    continue
            elif p.suffix.lower() in (".md", ".txt"):
                raw = p.read_text(encoding="utf-8", errors="replace").strip()
                if not raw:
                    continue
                meta: dict[str, str] = {}
                lines = raw.splitlines()
                body_start = 0
                if lines and lines[0].strip() == "---":
                    for i in range(1, len(lines)):
                        if lines[i].strip() == "---":
                            body_start = i + 1
                            break
                        if ":" in lines[i]:
                            k, v = lines[i].split(":", 1)
                            meta[k.strip().lower()] = v.strip().strip("'\"")
                body_lines = lines[body_start:]
                title = meta.get("title") or ""
                if not title and body_lines and body_lines[0].startswith("#"):
                    title = body_lines[0].lstrip("#").strip()
                    body_lines = body_lines[1:]
                self.upsert_research_note(
                    slug=p.stem,
                    title=title or p.stem.replace("_", " "),
                    body="\n".join(body_lines).strip(),
                    scope=meta.get("scope", "global"),
                    witnesses=meta.get("witnesses", ""),
                )
                imported += 1
        return imported

    def list_research_notes(self, verse_ref: str = "", lemma: str = "") -> list[dict[str, str]]:
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT slug, title, scope, witnesses, body, updated_at FROM research_notes ORDER BY slug ASC"
            ).fetchall()
            all_notes = [{k: str(r[k]) for k in r.keys()} for r in rows]
        if not verse_ref and not lemma:
            return all_notes
        v_low = verse_ref.lower().strip()
        l_norm = unicodedata.normalize("NFC", lemma.strip())
        matched: list[dict[str, str]] = []
        for n in all_notes:
            sc = n["scope"].lower()
            if (v_low and v_low in sc) or (l_norm and l_norm in n["scope"]):
                matched.append(n)
        return matched

    # ------------------------- Lexicon Search, Study Feed & Sync -------------------------

    def related_lexemes(self, lemma: str, limit: int = 4) -> list[dict[str, str]]:
        plain = self.strip_accents(lemma)
        if len(plain) < 3:
            return []
        prefix = plain[:4] if len(plain) >= 4 else plain[:3]
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT lemma, gloss, full_citation, pos FROM lexemes
                WHERE lemma_plain LIKE ? AND lemma != ?
                ORDER BY length(lemma_plain) ASC LIMIT ?
                """,
                (prefix + "%", unicodedata.normalize("NFC", lemma), limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def search_lexicon(self, query: str, limit: int = 12) -> list[dict[str, str]]:
        q = unicodedata.normalize("NFC", query.strip())
        if not q:
            with self._connect() as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    "SELECT lemma, gloss, full_citation, pos, strongs FROM lexemes LIMIT ?",
                    (limit,),
                ).fetchall()
                return [dict(r) for r in rows]

        plain = self.strip_accents(q)
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT lemma, gloss, full_citation, pos, strongs FROM lexemes
                WHERE lemma LIKE ? OR lemma_plain LIKE ? OR gloss LIKE ?
                ORDER BY
                    CASE WHEN lemma = ? THEN 0
                         WHEN lemma LIKE ? THEN 1
                         WHEN lemma_plain LIKE ? THEN 2
                         ELSE 3 END,
                    length(lemma) ASC
                LIMIT ?
                """,
                (
                    f"%{q}%",
                    f"{plain}%" if plain else f"%{q}%",
                    f"%{q}%",
                    q,
                    f"{q}%",
                    f"{plain}%" if plain else f"{q}%",
                    limit,
                ),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_study_feed(self) -> list[dict[str, str]]:
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, kind, greek, title, cue, detail, speak FROM study_feed ORDER BY id DESC"
            ).fetchall()
            return [{k: str(r[k]) for k in r.keys()} for r in rows]

    def save_study_card(
        self, kind: str, greek: str, title: str, cue: str, detail: str, speak: str
    ) -> bool:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO study_feed (kind, greek, title, cue, detail, speak)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (kind, unicodedata.normalize("NFC", greek), title, cue, detail, speak),
            )
            conn.commit()
        return True

    def save_bookmark(self, doc_id: str, verse_idx: int, token_idx: int) -> None:
        payload = json.dumps({"doc_id": doc_id, "verse_idx": verse_idx, "token_idx": token_idx})
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO state (key, value) VALUES ('bookmark', ?)", (payload,)
            )
            conn.commit()

    def load_bookmark(self) -> tuple[str, int, int] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM state WHERE key = 'bookmark'").fetchone()
            if not row:
                return None
            try:
                d = json.loads(row[0])
                return (str(d["doc_id"]), int(d["verse_idx"]), int(d["token_idx"]))
            except Exception:
                return None

    def sync_live_ggsd(self, base_url: str = "https://ggsd.fullmetalpacket.app") -> str:
        """Incrementally pull newly completed GGSD Matthew decodings over Wi-Fi."""
        from ggsd_sync import fetch_ggsd_progress, sync_ggsd_from_server

        res = sync_ggsd_from_server(self, base_url=base_url, workers=4, only_complete=False)
        self.sync_notes_dir()
        st = self.ggsd_stats()
        try:
            prog = fetch_ggsd_progress(base_url=base_url, timeout=6.0)
            live_str = f"245: {prog.get('n_done')}/{prog.get('n_total')} ({prog.get('status')})"
        except Exception:
            live_str = ""
        tail = f" · {live_str}" if live_str else ""
        return f"GGSD Sync: +{res['synced']} updated ({st['complete']}/{st['total']} complete){tail}"

    def sync_from_https(self, sync_env_path: Path = Path("/etc/gpi-reader/sync.env")) -> str:
        """Pull live GGSD updates + optional bundle tarball over HTTPS."""
        url = os.environ.get("GPI_SYNC_URL", "").strip()
        if not url and sync_env_path.is_file():
            for line in sync_env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("GPI_SYNC_URL="):
                    url = line.split("=", 1)[1].strip().strip("'\"")
        if not url:
            return self.sync_live_ggsd()

        import requests

        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        digest = hashlib.sha256(resp.content).hexdigest()[:12]
        with tempfile.NamedTemporaryFile(suffix=".tar", delete=False) as tmp:
            tmp.write(resp.content)
            tmp_path = Path(tmp.name)
        try:
            with tarfile.open(tmp_path) as tf:
                for member in tf.getmembers():
                    if member.name.startswith("/") or ".." in member.name:
                        raise ValueError(f"Unsafe archive path: {member.name}")
                tf.extractall(self.root_dir)
        finally:
            tmp_path.unlink(missing_ok=True)
        self.sync_notes_dir()
        self.manifest_path.write_text(
            json.dumps({"bundle_sha256_12": digest, "source": url}, indent=2) + "\n",
            encoding="utf-8",
        )
        return f"Synced remote bundle ({digest})"

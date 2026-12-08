"""Local SQLite/JSON store and optional HTTPS bundle sync for /var/lib/gpi-reader/."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tarfile
import tempfile
import unicodedata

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


@dataclass
class PassageDoc:
    doc_id: str
    title_en: str
    subtitle_en: str
    verses: list[dict[str, object]]  # [{"ref": "1:1", "tokens": [TokenEntry, ...]}]


class ReaderStore:
    """Manages texts/, lexicon.sqlite, manifest.json, bookmarks, and Study Feed."""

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
        self.db_path = self.root_dir / "lexicon.sqlite"
        self.manifest_path = self.root_dir / "manifest.json"
        self._ensure_dirs_and_tables()

    def _ensure_dirs_and_tables(self) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.texts_dir.mkdir(parents=True, exist_ok=True)
        self.audio_dir.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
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
        verses: list[dict[str, object]] = []
        for v in d.get("verses", []):
            toks = [
                TokenEntry(
                    verse=str(v["ref"]),
                    pos=t["pos"],
                    parse=t["parse"],
                    surface=unicodedata.normalize("NFC", t["surface"]),
                    word=unicodedata.normalize("NFC", t["word"]),
                    norm=unicodedata.normalize("NFC", t["norm"]),
                    lemma=unicodedata.normalize("NFC", t["lemma"]),
                )
                for t in v.get("tokens", [])
            ]
            verses.append({"ref": str(v["ref"]), "tokens": toks})
        return PassageDoc(
            doc_id=doc_id,
            title_en=d.get("title_en", doc_id),
            subtitle_en=d.get("subtitle_en", ""),
            verses=verses,
        )

    def lookup_lemma(self, lemma: str) -> dict[str, str] | None:
        norm = unicodedata.normalize("NFC", lemma.strip())
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM lexemes WHERE lemma = ?", (norm,)).fetchone()
            if row is None:
                plain = self.strip_accents(norm)
                row = conn.execute(
                    "SELECT * FROM lexemes WHERE lemma_plain = ? LIMIT 1", (plain,)
                ).fetchone()
            return dict(row) if row is not None else None

    def related_lexemes(self, lemma: str, limit: int = 4) -> list[dict[str, str]]:
        plain = self.strip_accents(lemma)
        if len(plain) < 3:
            return []
        prefix = plain[:4] if len(plain) >= 4 else plain[:3]
        with sqlite3.connect(self.db_path) as conn:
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
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    "SELECT lemma, gloss, full_citation, pos, strongs FROM lexemes LIMIT ?",
                    (limit,),
                ).fetchall()
                return [dict(r) for r in rows]

        plain = self.strip_accents(q)
        with sqlite3.connect(self.db_path) as conn:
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
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, kind, greek, title, cue, detail, speak FROM study_feed ORDER BY id DESC"
            ).fetchall()
            return [{k: str(r[k]) for k in r.keys()} for r in rows]

    def save_study_card(
        self, kind: str, greek: str, title: str, cue: str, detail: str, speak: str
    ) -> bool:
        with sqlite3.connect(self.db_path) as conn:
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
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO state (key, value) VALUES ('bookmark', ?)", (payload,)
            )
            conn.commit()

    def load_bookmark(self) -> tuple[str, int, int] | None:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT value FROM state WHERE key = 'bookmark'").fetchone()
            if not row:
                return None
            try:
                d = json.loads(row[0])
                return (str(d["doc_id"]), int(d["verse_idx"]), int(d["token_idx"]))
            except Exception:
                return None

    def sync_from_https(self, sync_env_path: Path = Path("/etc/gpi-reader/sync.env")) -> str:
        """Pull bundle tarball over HTTPS if GPI_SYNC_URL is configured."""
        url = os.environ.get("GPI_SYNC_URL", "").strip()
        if not url and sync_env_path.is_file():
            for line in sync_env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("GPI_SYNC_URL="):
                    url = line.split("=", 1)[1].strip().strip("'\"")
        if not url:
            return "Offline corpus ready (set GPI_SYNC_URL in /etc/gpi-reader/sync.env for remote sync)"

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
        self.manifest_path.write_text(
            json.dumps({"bundle_sha256_12": digest, "source": url}, indent=2) + "\n",
            encoding="utf-8",
        )
        return f"Synced remote bundle ({digest})"

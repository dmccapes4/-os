"""Logeion (anastrophe.uchicago.edu) dictionary & parse client with persistent local cache."""

from __future__ import annotations

import datetime
import json
from pathlib import Path
import threading
import time
from typing import Any
from bs4 import BeautifulSoup
import requests

EDITOR_DIR = Path(__file__).resolve().parent
CACHE_FILE = EDITOR_DIR / "data" / "logeion_cache.json"

LOGEION_WEB = "https://logeion.uchicago.edu"
LOGEION_API = "https://anastrophe.uchicago.edu/logeion-api"
LOGEION_REFERER = "https://logeion.uchicago.edu/"

_LOCK = threading.Lock()
_LAST_CALL_TS = 0.0
_RATE_LIMIT_SEC = 1.0

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "OttentosPolytonicEditor/0.1 (Greek study; local single-user cache)",
        "Accept": "application/json",
        "Referer": LOGEION_REFERER,
    }
)


def _strip_html(raw_html: str) -> str:
    return BeautifulSoup(raw_html, "lxml").get_text(separator=" ").strip()


def _rate_limited_get(endpoint: str, word: str) -> dict[str, Any]:
    global _LAST_CALL_TS
    with _LOCK:
        elapsed = time.time() - _LAST_CALL_TS
        if elapsed < _RATE_LIMIT_SEC:
            time.sleep(_RATE_LIMIT_SEC - elapsed)
        _LAST_CALL_TS = time.time()

    resp = SESSION.get(f"{LOGEION_API}/{endpoint}", params={"w": word}, timeout=18)
    resp.raise_for_status()
    return resp.json()


def _load_cache() -> dict[str, Any]:
    if not CACHE_FILE.exists():
        return {}
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_cache(cache: dict[str, Any]) -> None:
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_logeion_entry(word: str, hint_lemma: str | None = None) -> dict[str, Any]:
    """Fetch Logeion parses + shortdefs + LSJ/Middle Liddell/Abbott-Smith/Autenrieth entries.
    Preserves the full set of parses and dictionary witnesses without silent elimination.
    """
    clean = word.strip("·,;.!?'\"()[] ")
    if not clean:
        return {"ok": False, "word": word, "error": "empty query"}

    cache = _load_cache()
    cache_key = f"{clean}|{hint_lemma or ''}"
    if cache_key in cache:
        return cache[cache_key]

    retrieved_at = datetime.datetime.now(datetime.UTC).isoformat()
    web_url = f"{LOGEION_WEB}/{requests.utils.quote(clean)}"
    parses: list[dict[str, str]] = []
    lemma = hint_lemma or clean

    try:
        found = _rate_limited_get("find", clean)
        raw_parses = found.get("parses", [])
        for p in raw_parses:
            parses.append(
                {
                    "lemma": str(p.get("lemma", "")),
                    "parse": str(p.get("parse", "")),
                }
            )
        if raw_parses and not hint_lemma:
            lemma = str(raw_parses[0].get("lemma") or found.get("word") or clean)
    except Exception as exc:
        return {
            "ok": False,
            "word": clean,
            "lemma": lemma,
            "url": web_url,
            "retrieved_at": retrieved_at,
            "parses": [],
            "shortdefs": [],
            "dictionaries": [],
            "error": str(exc),
        }

    shortdefs: list[str] = []
    dictionaries: list[dict[str, str]] = []
    try:
        detail = _rate_limited_get("detail", lemma).get("detail", {})
        shortdefs = [str(s).strip() for s in detail.get("shortdef", []) if str(s).strip()]
        for dico in detail.get("dicos", []):
            dname = str(dico.get("dname", "")).strip()
            es = dico.get("es", [])
            if not es:
                continue
            cleaned_text = "\n".join(_strip_html(e) for e in es if e).strip()
            if not cleaned_text:
                continue
            dictionaries.append(
                {
                    "dictionary": dname or "Logeion",
                    "text": cleaned_text[:2800],
                }
            )
    except Exception as exc:
        result = {
            "ok": bool(parses),
            "word": clean,
            "lemma": lemma,
            "url": web_url,
            "retrieved_at": retrieved_at,
            "parses": parses,
            "shortdefs": shortdefs,
            "dictionaries": dictionaries,
            "error": f"detail error: {exc}",
        }
        return result

    result = {
        "ok": bool(parses or shortdefs or dictionaries),
        "word": clean,
        "lemma": lemma,
        "url": web_url,
        "retrieved_at": retrieved_at,
        "parses": parses,
        "shortdefs": shortdefs,
        "dictionaries": dictionaries,
    }
    cache[cache_key] = result
    _save_cache(cache)
    return result

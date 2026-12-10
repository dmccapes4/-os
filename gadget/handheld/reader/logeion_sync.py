"""Pure-stdlib UChicago Logeion dictionary & parse client for Koine Greek Reader.

Retrieves morphological parses (/find) and full dictionary witnesses (/detail) from
https://anastrophe.uchicago.edu/logeion-api without external HTML parser bloat,
preserving LSJ, Abbott-Smith NT, Middle Liddell, Autenrieth, and all numbered senses.
"""

from __future__ import annotations

import datetime
from html.parser import HTMLParser
import json
import threading
import time
import unicodedata
import urllib.parse
import urllib.request

LOGEION_WEB = "https://logeion.uchicago.edu"
LOGEION_API = "https://anastrophe.uchicago.edu/logeion-api"

PREFERRED_DICTIONARIES: tuple[str, ...] = (
    "LSJ",
    "Abbott-Smith NT",
    "Middle Liddell",
    "Autenrieth Homer",
    "Cunliffe Homer",
    "Pape",
    "Bailly 2024",
)

GRAVE_TO_ACUTE = str.maketrans({
    "ὰ": "ά", "ὲ": "έ", "ὴ": "ή", "ὶ": "ί", "ὸ": "ό", "ὺ": "ύ", "ὼ": "ώ",
    "ἂ": "ἄ", "ἒ": "ἔ", "ἢ": "ἤ", "ἲ": "ἴ", "ὂ": "ὄ", "ὢ": "ὤ",
    "ἃ": "ἅ", "ἓ": "ἕ", "ἣ": "ἥ", "ἳ": "ἵ", "ὃ": "ὅ", "ὓ": "ὕ", "ὣ": "ὥ",
    "ᾲ": "ᾴ", "ῂ": "ῄ", "ῴ": "ῴ", "ᾂ": "ᾄ", "ᾒ": "ᾔ", "ᾢ": "ᾤ",
    "ᾃ": "ᾅ", "ᾓ": "ᾕ", "ᾣ": "ᾥ", "ῒ": "ΐ", "ῢ": "ΰ",
    "Ὰ": "Ά", "Ὲ": "Έ", "Ὴ": "Ή", "Ὶ": "Ί", "Ὸ": "Ό", "Ὺ": "Ύ", "Ὼ": "Ώ",
})

_RATE_LOCK = threading.Lock()
_LAST_REQ_MONOTONIC = 0.0
_MIN_INTERVAL_SEC = 1.05


class _LogeionHTMLToText(HTMLParser):
    """Convert Logeion dictionary HTML to clean UTF-8 text while keeping sense breaks."""

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("li", "br", "p", "div"):
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("li", "p", "div"):
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def get_text(self) -> str:
        lines = [" ".join(ln.split()) for ln in "".join(self._parts).splitlines()]
        return "\n".join(ln for ln in lines if ln)


def html_to_plain(raw_html: str) -> str:
    parser = _LogeionHTMLToText()
    parser.feed(raw_html)
    parser.close()
    return unicodedata.normalize("NFC", parser.get_text())


def clean_greek_token(raw: str) -> str:
    stripped = raw.strip().strip("·,;.!?'\"()[]«»⸀⸁⸂⸃—-")
    return unicodedata.normalize("NFC", stripped)


def grave_to_acute(word: str) -> str:
    return unicodedata.normalize("NFC", word.translate(GRAVE_TO_ACUTE))


def _logeion_get(endpoint: str, params: dict[str, str], timeout: float = 20.0) -> dict[str, object]:
    global _LAST_REQ_MONOTONIC
    with _RATE_LOCK:
        wait = _MIN_INTERVAL_SEC - (time.monotonic() - _LAST_REQ_MONOTONIC)
        if wait > 0:
            time.sleep(wait)
        _LAST_REQ_MONOTONIC = time.monotonic()

    url = f"{LOGEION_API}/{endpoint}?{urllib.parse.urlencode(params)}"
    headers = {
        "User-Agent": "GadgetKoineReader/1.0 (GPi Case 2W; offline SQLite cache)",
        "Accept": "application/json",
        "Referer": f"{LOGEION_WEB}/",
    }
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=headers, method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Logeion {endpoint}({params.get('w')}) failed: {last_exc}")


def fetch_logeion(word: str, hint_lemma: str = "") -> dict[str, object]:
    """Fetch Logeion morphological parses, shortdefs, and full dictionary entries."""
    clean_w = clean_greek_token(word)
    clean_lemma = clean_greek_token(hint_lemma)
    if not clean_w and not clean_lemma:
        raise ValueError("Empty Greek query for Logeion.")

    query_forms = list(dict.fromkeys(
        q for q in (clean_w, grave_to_acute(clean_w), clean_lemma) if q
    ))

    parses: list[dict[str, str]] = []
    candidate_lemmas: list[str] = []
    if clean_lemma:
        candidate_lemmas.append(clean_lemma)

    for qf in query_forms[:2]:
        try:
            found = _logeion_get("find", {"w": qf})
        except Exception:
            continue
        raw_parses = found.get("parses")
        if isinstance(raw_parses, list):
            for p in raw_parses:
                if isinstance(p, dict):
                    lem = unicodedata.normalize("NFC", str(p.get("lemma") or "").strip())
                    prs = str(p.get("parse") or "").strip(" -")
                    entry = {"lemma": lem, "parse": prs}
                    if entry not in parses and (lem or prs):
                        parses.append(entry)
                    if lem and lem not in candidate_lemmas:
                        candidate_lemmas.append(lem)
        desc = str(found.get("description") or "").lower()
        found_word = unicodedata.normalize("NFC", str(found.get("word") or "").strip())
        if found_word and "closest alphabetic" not in desc and found_word not in candidate_lemmas:
            candidate_lemmas.append(found_word)
        if parses:
            break

    if not candidate_lemmas and clean_w:
        candidate_lemmas.append(grave_to_acute(clean_w))

    shortdefs: list[str] = []
    dictionaries: list[dict[str, str]] = []
    resolved_lemma = clean_lemma or (candidate_lemmas[0] if candidate_lemmas else clean_w)

    for cand_lem in candidate_lemmas:
        try:
            detail_Wrap = _logeion_get("detail", {"w": cand_lem, "type": "normal"})
        except Exception:
            continue
        detail = detail_Wrap.get("detail")
        if not isinstance(detail, dict):
            continue

        raw_sdefs = detail.get("shortdef")
        if isinstance(raw_sdefs, list):
            for s in raw_sdefs:
                st = str(s).strip()
                if st and st not in shortdefs:
                    shortdefs.append(st)

        raw_dicos = detail.get("dicos")
        by_name: dict[str, list[str]] = {}
        if isinstance(raw_dicos, list):
            for dico in raw_dicos:
                if not isinstance(dico, dict):
                    continue
                dname = str(dico.get("dname") or "").strip()
                es = dico.get("es")
                if not dname or dname == "Examples from the corpus" or not isinstance(es, list) or not es:
                    continue
                by_name[dname] = [str(seg) for seg in es if seg]

        ordered_names = list(dict.fromkeys([*PREFERRED_DICTIONARIES, *by_name.keys()]))
        for dname in ordered_names:
            if dname not in by_name:
                continue
            plain = html_to_plain("<br>".join(by_name[dname]))
            if plain:
                dictionaries.append({
                    "dictionary": dname,
                    "lemma": cand_lem,
                    "text": plain[:4500],
                })
        if dictionaries or shortdefs:
            resolved_lemma = cand_lem
            break

    target_for_url = resolved_lemma or clean_w
    return {
        "word": clean_w or resolved_lemma,
        "lemma": resolved_lemma,
        "url": f"{LOGEION_WEB}/{urllib.parse.quote(target_for_url)}",
        "retrieved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "parses": parses,
        "shortdefs": shortdefs,
        "dictionaries": dictionaries,
    }


def _strip_diacritics_lower(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text.lower())
        if unicodedata.category(ch) != "Mn" and ch.isalpha()
    )


def _detail_matches_lemma(shortdefs: list[str], expected_lemma: str) -> bool:
    if not shortdefs or not expected_lemma:
        return True
    head = shortdefs[0].split(",", 1)[0].strip()
    exp_plain = _strip_diacritics_lower(expected_lemma)
    head_plain = _strip_diacritics_lower(head)
    if not exp_plain or not head_plain:
        return True
    return exp_plain in head_plain or head_plain in exp_plain


def _extract_detail_payload(detail: dict[str, object], cand_lem: str) -> tuple[list[str], list[dict[str, str]]]:
    shortdefs: list[str] = []
    dictionaries: list[dict[str, str]] = []
    raw_sdefs = detail.get("shortdef")
    if isinstance(raw_sdefs, list):
        for s in raw_sdefs:
            st = str(s).strip()
            if st and st not in shortdefs:
                shortdefs.append(st)

    raw_dicos = detail.get("dicos")
    by_name: dict[str, list[str]] = {}
    if isinstance(raw_dicos, list):
        for dico in raw_dicos:
            if not isinstance(dico, dict):
                continue
            dname = str(dico.get("dname") or "").strip()
            es = dico.get("es")
            if not dname or dname == "Examples from the corpus" or not isinstance(es, list) or not es:
                continue
            by_name[dname] = [str(seg) for seg in es if seg]

    ordered_names = list(dict.fromkeys([*PREFERRED_DICTIONARIES, *by_name.keys()]))
    for dname in ordered_names:
        if dname not in by_name:
            continue
        plain = html_to_plain("<br>".join(by_name[dname]))
        if plain:
            dictionaries.append({
                "dictionary": dname,
                "lemma": cand_lem,
                "text": plain[:4500],
            })
    return shortdefs, dictionaries


def fetch_logeion_lemma(lemma: str, surface_fallback: str = "") -> dict[str, object]:
    """Fetch Logeion /detail directly for a known lemma (1 req/lemma instead of /find+/detail).

    Falls back to /find only when /detail is empty or exhibits a known Logeion headword routing
    mismatch (such as εἷς / μία routing to ἐν).
    """
    clean_lem = clean_greek_token(lemma)
    clean_surf = clean_greek_token(surface_fallback)
    if not clean_lem and not clean_surf:
        raise ValueError("Empty lemma for fetch_logeion_lemma")

    candidates = list(dict.fromkeys(
        c for c in (clean_lem, grave_to_acute(clean_lem), clean_surf, grave_to_acute(clean_surf)) if c
    ))

    for cand in candidates:
        try:
            wrap = _logeion_get("detail", {"w": cand, "type": "normal"})
        except Exception:
            continue
        detail = wrap.get("detail")
        if not isinstance(detail, dict):
            continue
        shortdefs, dictionaries = _extract_detail_payload(detail, cand)
        if (shortdefs or dictionaries) and _detail_matches_lemma(shortdefs, clean_lem or cand):
            return {
                "word": clean_surf or clean_lem or cand,
                "lemma": clean_lem or cand,
                "url": f"{LOGEION_WEB}/{urllib.parse.quote(cand)}",
                "retrieved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "parses": [],
                "shortdefs": shortdefs,
                "dictionaries": dictionaries,
            }

    # Fallback to full /find + /detail workflow if direct lemma detail missed or misrouted
    return fetch_logeion(clean_surf or clean_lem, hint_lemma=clean_lem)

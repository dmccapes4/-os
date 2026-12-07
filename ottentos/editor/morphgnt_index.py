"""Local Forked MorphGNT + Velora Conceptual Language indexer and fuzzy/phonetic matcher."""

from __future__ import annotations

from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import unicodedata
from typing import Any
import yaml

EDITOR_DIR = Path(__file__).resolve().parent
DATA_DIR = EDITOR_DIR / "data"
CACHE_PATH = DATA_DIR / "morphgnt_index_cache.json"

MORPHGNT_ROOT = Path("/home/dylanmccapes/dev/GrammaticalGeometrySpaceDriver/morphgnt")
LEXEMES_YAML = MORPHGNT_ROOT / "lexicon" / "lexemes.yaml"
SBLGNT_DIR = MORPHGNT_ROOT / "sblgnt"
VELORA_LEXICON = Path("/home/dylanmccapes/dev/conceptual_language/LEXICON_v0.json")


def strip_diacritics(text: str) -> str:
    """Lowercase NFC Greek/Latin string with all combining marks stripped and ς -> σ."""
    nfd = unicodedata.normalize("NFD", text.lower())
    base = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return unicodedata.normalize("NFC", base).replace("ς", "σ")


_GREEK_TO_LATIN_SKEL = str.maketrans(
    {
        "α": "a",
        "β": "b",
        "γ": "g",
        "δ": "d",
        "ε": "e",
        "ζ": "z",
        "η": "e",
        "θ": "th",
        "ι": "i",
        "κ": "k",
        "λ": "l",
        "μ": "m",
        "ν": "n",
        "ξ": "ks",
        "ο": "o",
        "π": "p",
        "ρ": "r",
        "σ": "s",
        "ς": "s",
        "τ": "t",
        "υ": "u",
        "φ": "ph",
        "χ": "kh",
        "ψ": "ps",
        "ω": "o",
    }
)


def phonetic_skeleton(text: str) -> str:
    """Map Greek or English phonetic string into a normalized Latin skeleton for speech/fuzzy matching."""
    s = strip_diacritics(text)
    s = s.translate(_GREEK_TO_LATIN_SKEL)
    s = re.sub(r"[^a-z]", "", s)
    # Collapse common English/Greek spelling equivalences
    s = s.replace("ch", "kh").replace("f", "ph").replace("c", "k").replace("y", "u").replace("v", "b")
    return s


BOOK_CODES = {
    "61": "Matt", "62": "Mark", "63": "Luke", "64": "John", "65": "Acts",
    "66": "Rom", "67": "1Cor", "68": "2Cor", "69": "Gal", "70": "Eph",
    "71": "Phil", "72": "Col", "73": "1Thess", "74": "2Thess", "75": "1Tim",
    "76": "2Tim", "77": "Titus", "78": "Phlm", "79": "Heb", "80": "Jas",
    "81": "1Pet", "82": "2Pet", "83": "1John", "84": "2John", "85": "3John",
    "86": "Jude", "87": "Rev",
}


class MorphGNTIndex:
    """Fast local lookup over vendored MorphGNT lexemes + SBLGNT surface forms + Velora roots."""

    def __init__(self) -> None:
        self.lemmas: dict[str, dict[str, Any]] = {}
        self.surface_to_lemmas: dict[str, list[dict[str, str]]] = {}
        self.stripped_to_lemmas: dict[str, list[str]] = {}
        self.velora_roots: list[dict[str, Any]] = []
        self._loaded = False

    def ensure_loaded(self) -> None:
        if self._loaded:
            return
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if CACHE_PATH.exists():
            try:
                cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
                self.lemmas = cached["lemmas"]
                self.surface_to_lemmas = cached["surface_to_lemmas"]
                self.stripped_to_lemmas = cached["stripped_to_lemmas"]
                self.velora_roots = cached.get("velora_roots", [])
                self._loaded = True
                return
            except Exception:
                pass
        self._build_and_save_cache()
        self._loaded = True

    def _build_and_save_cache(self) -> None:
        if LEXEMES_YAML.exists():
            raw_lex = yaml.safe_load(LEXEMES_YAML.read_text(encoding="utf-8")) or {}
            for lemma, info in raw_lex.items():
                if not isinstance(info, dict):
                    continue
                entry = {
                    "lemma": lemma,
                    "pos": str(info.get("pos", "")),
                    "citation": str(info.get("full-citation-form", lemma)),
                    "gloss": str(info.get("gloss", "")),
                    "dodson": str(info.get("dodson-entry", "")),
                    "strongs": str(info.get("strongs", "")),
                    "skel": phonetic_skeleton(lemma),
                }
                self.lemmas[lemma] = entry
                st = strip_diacritics(lemma)
                self.stripped_to_lemmas.setdefault(st, []).append(lemma)

        if SBLGNT_DIR.exists():
            for txt_file in sorted(SBLGNT_DIR.glob("*-morphgnt.txt")):
                book_prefix = txt_file.name[:2]
                book_name = BOOK_CODES.get(book_prefix, book_prefix)
                with txt_file.open("r", encoding="utf-8") as f:
                    for line in f:
                        parts = line.split()
                        if len(parts) < 7:
                            continue
                        bcv, pos, parse_code, _text_raw, _word, norm_word, lemma = parts[:7]
                        ch = int(bcv[2:4])
                        vs = int(bcv[4:6])
                        ref = f"{book_name} {ch}:{vs}"
                        norm = unicodedata.normalize("NFC", norm_word)
                        bucket = self.surface_to_lemmas.setdefault(norm, [])
                        if not any(x["lemma"] == lemma and x["parse"] == parse_code for x in bucket):
                            if len(bucket) < 6:
                                bucket.append(
                                    {"lemma": lemma, "pos": pos, "parse": parse_code, "sample_ref": ref}
                                )
                        st_surf = strip_diacritics(norm)
                        lst = self.stripped_to_lemmas.setdefault(st_surf, [])
                        if lemma not in lst and len(lst) < 8:
                            lst.append(lemma)

        if VELORA_LEXICON.exists():
            try:
                vdata = json.loads(VELORA_LEXICON.read_text(encoding="utf-8"))
                self.velora_roots = vdata.get("roots", []) if isinstance(vdata, dict) else []
            except Exception:
                self.velora_roots = []

        CACHE_PATH.write_text(
            json.dumps(
                {
                    "lemmas": self.lemmas,
                    "surface_to_lemmas": self.surface_to_lemmas,
                    "stripped_to_lemmas": self.stripped_to_lemmas,
                    "velora_roots": self.velora_roots,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def lookup_word(self, word: str) -> dict[str, Any]:
        """Look up a Greek word (exact surface, lemma, or diacritic-stripped) in vendored MorphGNT."""
        self.ensure_loaded()
        norm = unicodedata.normalize("NFC", word.strip("·,;.!?'\"()[] "))
        if not norm:
            return {"found": False, "matches": [], "surface_parses": []}

        surface_parses = list(self.surface_to_lemmas.get(norm, []))
        candidate_lemmas: list[str] = []

        if norm in self.lemmas:
            candidate_lemmas.append(norm)
        for sp in surface_parses:
            if sp["lemma"] not in candidate_lemmas:
                candidate_lemmas.append(sp["lemma"])

        stripped = strip_diacritics(norm)
        for lem in self.stripped_to_lemmas.get(stripped, []):
            if lem not in candidate_lemmas:
                candidate_lemmas.append(lem)

        matches = [self.lemmas[lem] for lem in candidate_lemmas if lem in self.lemmas][:6]
        return {
            "found": bool(matches or surface_parses),
            "surface": norm,
            "surface_parses": surface_parses,
            "matches": matches,
        }

    def closest_candidates(self, query_or_greek_list: list[str], english_hint: str = "", limit: int = 8) -> list[dict[str, Any]]:
        """Find closest MorphGNT lemmas by Greek spelling, phonetic skeleton, and English gloss."""
        self.ensure_loaded()
        seen: set[str] = set()
        results: list[tuple[int, dict[str, Any]]] = []

        # 1. Direct & stripped matches on candidate Greek words
        skels: list[str] = []
        for g in query_or_greek_list:
            info = self.lookup_word(g)
            for m in info.get("matches", []):
                if m["lemma"] not in seen:
                    seen.add(m["lemma"])
                    results.append((100, m))
            sk = phonetic_skeleton(g)
            if sk:
                skels.append(sk)

        eng_tokens = [
            w for w in re.findall(r"[a-z]{3,}", english_hint.lower())
            if w not in {"the", "and", "for", "word", "greek", "what", "like", "means", "meaning", "with", "that"}
        ]
        hint_skel = phonetic_skeleton(english_hint)
        if hint_skel and len(hint_skel) <= 14:
            skels.append(hint_skel)

        # 2. Score remaining lemmas by phonetic skeleton proximity & gloss overlap
        for lem, entry in self.lemmas.items():
            if lem in seen:
                continue
            score = 0
            eskel = entry.get("skel", "")
            gloss_low = entry.get("gloss", "").lower()

            for sk in skels:
                if not sk or not eskel:
                    continue
                if eskel == sk:
                    score = max(score, 88)
                elif eskel.startswith(sk) or sk.startswith(eskel):
                    diff = abs(len(eskel) - len(sk))
                    if diff <= 4:
                        score = max(score, 76 - diff * 5)
                elif abs(len(eskel) - len(sk)) <= 3 and eskel[0] == sk[0]:
                    sim = SequenceMatcher(None, sk, eskel).ratio()
                    if sim >= 0.68:
                        score = max(score, int(sim * 82))
                    elif len(sk) >= 4 and eskel[:3] == sk[:3]:
                        score = max(score, 58)

            for tok in eng_tokens:
                if re.search(rf"\b{re.escape(tok)}\b", gloss_low):
                    score += 65
                elif tok in gloss_low:
                    score += 35

            if score >= 55:
                results.append((score, entry))

        results.sort(key=lambda pair: (-pair[0], len(pair[1]["lemma"])))
        out = [item for _, item in results[:limit]]

        # Also check Velora conceptual roots if English/Velora match exists
        for r in self.velora_roots:
            vel = str(r.get("vel", "")).lower()
            en = str(r.get("en", "")).lower()
            if (vel and vel in english_hint.lower().split()) or (en and en in eng_tokens):
                out.append(
                    {
                        "lemma": f"[Velora] {r.get('vel')} ({r.get('en')})",
                        "pos": "ROOT",
                        "citation": f"{r.get('vel')} / {r.get('cal', '')}",
                        "gloss": str(r.get("note", r.get("en", ""))),
                        "dodson": "",
                        "strongs": str(r.get("id", "")),
                        "skel": vel,
                    }
                )
        return out[:limit]

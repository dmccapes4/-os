"""Persistent Study Feed (newest-first), Fuzzy Search, and Background Workers
for TTL (libespeak-ng), Ollama RTX-3060, ElevenLabs, MorphGNT, Logeion, and Mic STT.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import queue
import threading
import time
from typing import Any
import uuid

from audio_and_llm import (
    AudioPlayer,
    MicRecorder,
    analyze_greek_shape_ollama,
    analyze_spoken_transcript_ollama,
    synthesize_elevenlabs,
    synthesize_ttl,
    transcribe_wav_local,
)
from logeion_client import fetch_logeion_entry
from morphgnt_index import MorphGNTIndex, strip_diacritics
from validator import MatrixValidator

EDITOR_DIR = Path(__file__).resolve().parent
DATA_DIR = EDITOR_DIR / "data"
FEED_JSONL_PATH = DATA_DIR / "study_feed.jsonl"
ACCENT_RULES_PATH = EDITOR_DIR / "rules" / "accent_narrations.jsonl"


def _now_ts() -> float:
    return time.time()


@dataclass
class StudyEntry:
    id: str
    kind: str  # "accent" | "word_ttl" | "char_ttl" | "lex_eleven" | "mic_lookup"
    created_ts: float
    greek: str
    title: str
    subtitle: str = ""
    unit_kind: str = "word"  # "word" | "char" | "accent" | "mic"
    syllables: str = ""
    ipa_attic: str = ""
    ipa_koine: str = ""
    phonetic_english: str = ""
    sound_cue: str = ""
    shape_association: str = ""
    greek_sentence: str = ""
    sentence_translation: str = ""
    grammar_ancient: str = ""
    grammar_koine: str = ""
    transcript_raw: str = ""
    ttl_wav: str = ""
    eleven_wav: str = ""
    mic_wav: str = ""
    morphgnt: dict[str, Any] = field(default_factory=dict)
    logeion: dict[str, Any] = field(default_factory=dict)
    llm_candidates: list[dict[str, Any]] = field(default_factory=list)
    status: str = "ready"

    def resolve_audio_path(self, attr: str) -> Path | None:
        val = getattr(self, attr, "")
        if not val:
            return None
        p = Path(val)
        if not p.is_absolute():
            p = EDITOR_DIR / p
        return p if p.exists() else None

    def searchable_blob(self) -> str:
        morph_bits: list[str] = []
        for hit in self.morphgnt.get("matches", [])[:5]:
            morph_bits.append(f"{hit.get('lemma', '')} {hit.get('gloss', '')}")
        for cand in self.morphgnt.get("closest", [])[:6]:
            morph_bits.append(f"{cand.get('lemma', '')} {cand.get('gloss', '')}")
        log_bits = " ".join(self.logeion.get("shortdefs", [])[:8])
        for d in self.logeion.get("dictionaries", [])[:4]:
            log_bits += " " + d.get("text", "")[:240]
        raw = " ".join(
            [
                self.greek,
                strip_diacritics(self.greek),
                self.title,
                self.subtitle,
                self.syllables,
                self.phonetic_english,
                self.sound_cue,
                self.shape_association,
                self.greek_sentence,
                self.sentence_translation,
                self.grammar_ancient,
                self.grammar_koine,
                self.transcript_raw,
                " ".join(morph_bits),
                log_bits,
            ]
        )
        return raw.lower()


def fuzzy_score(query: str, entry: StudyEntry) -> float:
    """Multi-term + subsequence fuzzy matcher over Greek (polytonic + stripped) and English."""
    q = query.strip().lower()
    if not q:
        return 1.0
    blob = entry.searchable_blob()
    blob_stripped = strip_diacritics(blob)
    terms = [t for t in q.split() if t]
    total = 0.0
    for term in terms:
        t_strip = strip_diacritics(term)
        gk_low = entry.greek.lower()
        gk_strip = strip_diacritics(gk_low)
        if term in gk_low or (t_strip and t_strip in gk_strip):
            total += 100.0
            continue
        if term in entry.title.lower():
            total += 75.0
            continue
        if term in blob or (t_strip and t_strip in blob_stripped):
            total += 45.0
            continue
        short_hay = f"{gk_low} {gk_strip} {entry.title.lower()} {entry.subtitle.lower()} {entry.phonetic_english.lower()}"
        it = iter(short_hay)
        if all(ch in it for ch in term):
            total += 18.0
        else:
            return 0.0
    return total


class StudyStore:
    """Owns the newest-first StudyEntry list, persistent JSONL storage, and worker threads."""

    def __init__(self, validator: MatrixValidator) -> None:
        self.validator = validator
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.entries: list[StudyEntry] = []
        self.ui_events: queue.Queue[tuple[str, str]] = queue.Queue()

        self.player = AudioPlayer()
        self.recorder = MicRecorder()
        self.auto_play_ttl_on_word: bool = True

        self._morph_index: MorphGNTIndex | None = None
        self._morph_lock = threading.Lock()
        self._load_all()

    def get_morph_index(self) -> MorphGNTIndex:
        with self._morph_lock:
            if self._morph_index is None:
                idx = MorphGNTIndex()
                idx.ensure_loaded()
                self._morph_index = idx
            return self._morph_index

    def _query_morphgnt_bundle(self, greek_target: str, extra_cands: list[str] | None = None, eng_hint: str = "") -> dict[str, Any]:
        idx = self.get_morph_index()
        direct = idx.lookup_word(greek_target)
        cand_list = [greek_target] + (extra_cands or [])
        closest = idx.closest_candidates(cand_list, english_hint=eng_hint, limit=8)
        exact_lemmas = {m["lemma"] for m in direct.get("matches", [])}
        closest_filtered = [c for c in closest if c["lemma"] not in exact_lemmas]
        return {
            "found": direct.get("found", False),
            "surface": direct.get("surface", greek_target),
            "matches": direct.get("matches", []),
            "surface_parses": direct.get("surface_parses", []),
            "closest": closest_filtered,
        }

    def _load_all(self) -> None:
        loaded: dict[str, StudyEntry] = {}
        if ACCENT_RULES_PATH.exists():
            base_ts = 1764900000.0
            lines = [ln for ln in ACCENT_RULES_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
            for i, ln in enumerate(lines):
                row = json.loads(ln)
                eid = row["id"]
                loaded[eid] = StudyEntry(
                    id=eid,
                    kind="accent",
                    created_ts=base_ts + (len(lines) - i),
                    greek=row["headword"],
                    title=row["title"],
                    subtitle=row["sound_cue"],
                    unit_kind="accent",
                    phonetic_english=row.get("keypad", ""),
                    sound_cue=row["sound_cue"],
                    greek_sentence=row["greek_sentence"],
                    sentence_translation=row["sentence_translation"],
                    grammar_ancient=row["grammar_ancient"],
                    grammar_koine=row["grammar_koine"],
                    eleven_wav=row.get("eleven_wav", ""),
                    status="ready",
                )

        if FEED_JSONL_PATH.exists():
            for ln in FEED_JSONL_PATH.read_text(encoding="utf-8").splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    d = json.loads(ln)
                    ent = StudyEntry(**d)
                    loaded[ent.id] = ent
                except Exception:
                    continue

        with self._lock:
            self.entries = sorted(loaded.values(), key=lambda e: e.created_ts, reverse=True)

    def _persist_user_entries(self) -> None:
        with self._lock:
            user_rows = [asdict(e) for e in self.entries if not e.id.startswith("accent_")]
        tmp = FEED_JSONL_PATH.with_suffix(".jsonl.tmp")
        with tmp.open("w", encoding="utf-8") as f:
            for r in user_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        tmp.replace(FEED_JSONL_PATH)

    def upsert_entry(self, entry: StudyEntry, bump_to_top: bool = True) -> None:
        if bump_to_top:
            entry.created_ts = _now_ts()
        with self._lock:
            self.entries = [e for e in self.entries if e.id != entry.id]
            self.entries.append(entry)
            self.entries.sort(key=lambda e: e.created_ts, reverse=True)
        if not entry.id.startswith("accent_"):
            self._persist_user_entries()

    def get_entry(self, entry_id: str) -> StudyEntry | None:
        with self._lock:
            for e in self.entries:
                if e.id == entry_id:
                    return e
        return None

    def search(self, query: str) -> list[StudyEntry]:
        with self._lock:
            snapshot = list(self.entries)
        q = query.strip()
        if not q:
            return snapshot
        scored: list[tuple[float, float, StudyEntry]] = []
        for e in snapshot:
            sc = fuzzy_score(q, e)
            if sc > 0:
                scored.append((sc, e.created_ts, e))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in scored]

    def _describe_single_char_matrix(self, ch: str) -> tuple[str, str]:
        rec = self.validator.record_for_glyph(ch)
        if rec is not None:
            sub = " + iota subscript" if rec.iota_sub else ""
            return (
                f"{rec.cp} · {rec.label}{sub} ({rec.series})",
                f"Matrix cue: \"{rec.cue}\" · base={rec.base}, onset={rec.onset}, cadence={rec.cadence}",
            )
        return ("", "")

    # ── Async Job 1: Phonetic Breakdown + TTL (`libespeak-ng`) for Word or Char ──

    def submit_ttl_breakdown(
        self,
        target: str,
        unit_kind: str = "word",
        play_immediately: bool = True,
        source_note: str = "",
    ) -> str:
        clean = target.strip()
        if not clean:
            return ""
        eid = f"ttl_{uuid.uuid4().hex[:10]}"
        mat_title, mat_cue = self._describe_single_char_matrix(clean) if len(clean) == 1 else ("", "")
        placeholder = StudyEntry(
            id=eid,
            kind="char_ttl" if unit_kind == "char" else "word_ttl",
            created_ts=_now_ts(),
            greek=clean,
            title=f"{clean}  ·  {'Char' if unit_kind == 'char' else 'Shape/Word'} TTL",
            subtitle=mat_title or source_note or "Analyzing phonetics on RTX 3060 + synthesizing TTL…",
            unit_kind=unit_kind,
            sound_cue=mat_cue,
            status="pending",
        )
        self.upsert_entry(placeholder, bump_to_top=True)

        def _worker() -> None:
            try:
                morph = self._query_morphgnt_bundle(clean)
                m_hint = ""
                if morph.get("matches"):
                    m0 = morph["matches"][0]
                    m_hint = f"{m0.get('citation')} ({m0.get('pos')}): {m0.get('gloss')}"
                llm = analyze_greek_shape_ollama(clean, unit_kind=unit_kind, morph_hint=m_hint)
                speakable = str(llm.get("ttl_speakable") or clean)
                wav = synthesize_ttl(speakable, greek_surface=clean)

                real_badge = "Attested Greek" if morph["matches"] else "Phonetic Shape"
                gloss_hint = morph["matches"][0].get("gloss", "") if morph["matches"] else ""
                syl_list = llm.get("syllables", [clean])
                syl_str = " · ".join(str(s) for s in syl_list) if isinstance(syl_list, list) else str(syl_list)

                placeholder.title = f"{clean}  ·  {llm.get('phonetic_koine') or speakable}"
                placeholder.subtitle = f"[{real_badge}] {gloss_hint or llm.get('diacritic_breakdown', '')}".strip()
                placeholder.syllables = syl_str
                placeholder.ipa_attic = str(llm.get("phonetic_ancient", ""))
                placeholder.ipa_koine = str(llm.get("phonetic_koine", ""))
                placeholder.phonetic_english = f"{speakable}  {llm.get('ipa', '')}".strip()
                placeholder.sound_cue = (
                    (mat_cue + "  │  " if mat_cue else "")
                    + f"Attic: {placeholder.ipa_attic}  ·  Koine: {placeholder.ipa_koine}"
                ).strip()
                placeholder.shape_association = str(llm.get("diacritic_breakdown", ""))
                placeholder.grammar_ancient = str(llm.get("grammar_ancient_koine", ""))
                placeholder.morphgnt = morph
                if wav is not None:
                    placeholder.ttl_wav = str(wav.relative_to(EDITOR_DIR))
                placeholder.status = "ready"
                self.upsert_entry(placeholder, bump_to_top=False)
                if play_immediately and wav is not None:
                    self.player.play(wav)
                self.ui_events.put(("flash", f"TTL ready: {clean} -> {speakable}"))
            except Exception as exc:
                placeholder.status = "error"
                placeholder.subtitle = f"TTL error: {exc}"
                self.upsert_entry(placeholder, bump_to_top=False)

        threading.Thread(target=_worker, daemon=True).start()
        return eid

    # ── Async Job 2: ElevenLabs Narration + Logeion + Forked MorphGNT Storage ──

    def submit_elevenlabs_and_lexicon(
        self,
        target: str,
        unit_kind: str = "word",
        existing_entry_id: str | None = None,
        play_immediately: bool = True,
    ) -> str:
        clean = target.strip()
        if not clean:
            return ""

        existing = self.get_entry(existing_entry_id) if existing_entry_id else None
        eid = existing.id if existing is not None else f"lex_{uuid.uuid4().hex[:10]}"
        mat_title, mat_cue = self._describe_single_char_matrix(clean) if len(clean) == 1 else ("", "")

        entry = existing or StudyEntry(
            id=eid,
            kind="lex_eleven",
            created_ts=_now_ts(),
            greek=clean,
            title=f"{clean}  ·  ElevenLabs + Logeion + MorphGNT",
            subtitle=mat_title or "Querying MorphGNT, Logeion, Ollama & ElevenLabs…",
            unit_kind=unit_kind,
            sound_cue=mat_cue,
            status="pending",
        )
        if not entry.id.startswith("accent_"):
            entry.kind = "lex_eleven"
        entry.status = "pending"
        self.upsert_entry(entry, bump_to_top=True)

        def _worker() -> None:
            try:
                morph = self._query_morphgnt_bundle(clean)
                preferred_lemma = morph["matches"][0]["lemma"] if morph.get("matches") else None
                m_hint = ""
                if morph.get("matches"):
                    m0 = morph["matches"][0]
                    m_hint = f"{m0.get('citation')} ({m0.get('pos')}): {m0.get('gloss')}"
                log_res = fetch_logeion_entry(clean, hint_lemma=preferred_lemma)
                llm = analyze_greek_shape_ollama(clean, unit_kind=unit_kind, morph_hint=m_hint)

                if not entry.ttl_wav:
                    ttl_w = synthesize_ttl(str(llm.get("ttl_speakable") or clean), greek_surface=clean)
                    if ttl_w is not None:
                        entry.ttl_wav = str(ttl_w.relative_to(EDITOR_DIR))

                primary_gloss = ""
                if morph.get("matches"):
                    primary_gloss = morph["matches"][0].get("gloss", "")
                elif log_res.get("shortdefs"):
                    primary_gloss = log_res["shortdefs"][0]
                elif morph.get("closest"):
                    c0 = morph["closest"][0]
                    primary_gloss = f"closest attested {c0.get('lemma', '')}: {c0.get('gloss', '')}"

                narration_text = f"{clean}. "
                if len(clean) > 1:
                    narration_text += f"{clean}. "
                if primary_gloss:
                    narration_text += f"Meaning: {primary_gloss}."
                elif mat_title:
                    narration_text += f"{mat_title}."

                el_wav = synthesize_elevenlabs(narration_text)
                if el_wav is not None:
                    entry.eleven_wav = str(el_wav.relative_to(EDITOR_DIR))

                syl_list = llm.get("syllables", [clean])
                syl_str = " · ".join(str(s) for s in syl_list) if isinstance(syl_list, list) else str(syl_list)

                entry.morphgnt = morph
                entry.logeion = log_res
                entry.syllables = entry.syllables or syl_str
                entry.ipa_attic = entry.ipa_attic or str(llm.get("phonetic_ancient", ""))
                entry.ipa_koine = entry.ipa_koine or str(llm.get("phonetic_koine", ""))
                entry.phonetic_english = entry.phonetic_english or f"{llm.get('ttl_speakable', '')} {llm.get('ipa', '')}".strip()
                entry.shape_association = entry.shape_association or str(llm.get("diacritic_breakdown", ""))
                entry.grammar_ancient = entry.grammar_ancient or str(llm.get("grammar_ancient_koine", ""))
                entry.sound_cue = (
                    (mat_cue + "  │  " if mat_cue else "")
                    + f"Attic: {entry.ipa_attic}  ·  Koine: {entry.ipa_koine}"
                ).strip()

                lemma_disp = log_res.get("lemma") or (morph["matches"][0]["lemma"] if morph.get("matches") else clean)
                if not entry.id.startswith("accent_"):
                    entry.title = f"{clean} ({lemma_disp})  ·  ★ ElevenLabs + Logeion"
                    entry.subtitle = primary_gloss or entry.shape_association or "Stored with MorphGNT + Logeion"
                entry.status = "ready"
                self.upsert_entry(entry, bump_to_top=False)

                if play_immediately and el_wav is not None:
                    self.player.play(el_wav)
                self.ui_events.put(("flash", f"Saved ★ {clean}: {primary_gloss[:48] or 'ElevenLabs + Logeion'}"))
            except Exception as exc:
                entry.status = "error"
                entry.subtitle = f"Lookup error: {exc}"
                self.upsert_entry(entry, bump_to_top=False)

        threading.Thread(target=_worker, daemon=True).start()
        return eid

    # ── Async Job 3: Microphone Recording -> STT -> Ollama Greek -> MorphGNT + Logeion ──

    def toggle_mic_capture(self) -> tuple[bool, str]:
        if not self.recorder.is_recording:
            try:
                out = self.recorder.start()
                return True, f"● Recording mic ({out.name}) — speak now, then press F6 or [Stop Mic]"
            except Exception as exc:
                return False, f"Mic error: {exc}"

        wav_path = self.recorder.stop()
        if wav_path is None or not wav_path.exists():
            return False, "No microphone audio captured"

        eid = f"mic_{uuid.uuid4().hex[:10]}"
        rel_mic = str(wav_path.relative_to(EDITOR_DIR)) if wav_path.is_relative_to(EDITOR_DIR) else str(wav_path)
        entry = StudyEntry(
            id=eid,
            kind="mic_lookup",
            created_ts=_now_ts(),
            greek="[MIC] …",
            title="[MIC] Processing spoken audio…",
            subtitle="faster-whisper STT -> RTX 3060 Greek letters -> MorphGNT + Logeion",
            unit_kind="mic",
            mic_wav=rel_mic,
            status="pending",
        )
        self.upsert_entry(entry, bump_to_top=True)

        def _worker() -> None:
            try:
                transcript = transcribe_wav_local(wav_path).strip()
                entry.transcript_raw = transcript

                if not transcript:
                    entry.greek = "[MIC] (silence)"
                    entry.title = "[MIC] No clear speech detected"
                    entry.subtitle = "Click [Rec Mic] and speak a Greek sound, syllable, or word clearly"
                    entry.status = "ready"
                    self.upsert_entry(entry, bump_to_top=False)
                    return

                llm = analyze_spoken_transcript_ollama(transcript)
                phon_list = llm.get("phonetic_greek_spellings", [])
                sem_list = llm.get("semantic_greek_lemmas", [])
                all_gk = [g for g in (phon_list + sem_list) if g]
                primary_gk = all_gk[0] if all_gk else transcript

                morph = self._query_morphgnt_bundle(primary_gk, extra_cands=all_gk[1:], eng_hint=transcript)
                pref_lemma = (
                    morph["matches"][0]["lemma"]
                    if morph.get("matches")
                    else (morph["closest"][0]["lemma"] if morph.get("closest") else None)
                )
                log_res = fetch_logeion_entry(primary_gk, hint_lemma=pref_lemma)
                ttl_w = synthesize_ttl(str(llm.get("ttl_speakable") or primary_gk), greek_surface=primary_gk)
                if ttl_w is not None:
                    entry.ttl_wav = str(ttl_w.relative_to(EDITOR_DIR))

                best_meaning = ""
                if morph.get("matches"):
                    best_meaning = f"{morph['matches'][0]['lemma']}: {morph['matches'][0]['gloss']}"
                elif log_res.get("shortdefs"):
                    best_meaning = f"{log_res.get('lemma', primary_gk)}: {log_res['shortdefs'][0]}"
                elif morph.get("closest"):
                    best_meaning = f"Closest {morph['closest'][0]['lemma']}: {morph['closest'][0]['gloss']}"

                entry.greek = primary_gk
                entry.title = f"[MIC] {primary_gk}  ·  \"{transcript}\""
                entry.subtitle = best_meaning or str(llm.get("variations_note", ""))
                entry.sound_cue = f"Phonetic spellings: {', '.join(phon_list[:5])}"
                entry.shape_association = str(llm.get("variations_note", ""))
                entry.llm_candidates = [
                    {"greek": g, "diacritics_note": "Phonetic match" if g in phon_list else "Semantic lemma", "why_match": transcript}
                    for g in all_gk[:6]
                ]
                entry.morphgnt = morph
                entry.logeion = log_res
                entry.status = "ready"
                self.upsert_entry(entry, bump_to_top=False)
                self.ui_events.put(("flash", f"MIC matched {primary_gk} -> {best_meaning[:46]}"))
            except Exception as exc:
                entry.status = "error"
                entry.title = "[MIC] Analysis error"
                entry.subtitle = str(exc)
                self.upsert_entry(entry, bump_to_top=False)

        threading.Thread(target=_worker, daemon=True).start()
        return False, "Stopped mic — transcribing & matching MorphGNT + Logeion…"

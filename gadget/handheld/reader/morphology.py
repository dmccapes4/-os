"""Plain-English MorphGNT decoder, Koine pronunciation cues, and diacritic cards."""

from __future__ import annotations

from dataclasses import dataclass
import unicodedata

POS_NAMES: dict[str, str] = {
    "N-": "Noun",
    "V-": "Verb",
    "A-": "Adjective",
    "RA": "Definite Article",
    "RD": "Demonstrative Pronoun",
    "RI": "Interrogative / Indefinite Pronoun",
    "RP": "Personal Pronoun",
    "RR": "Relative Pronoun",
    "P-": "Preposition",
    "C-": "Conjunction",
    "D-": "Adverb",
    "I-": "Interjection",
    "X-": "Particle",
}

PERSON_NAMES = {"1": "1st person", "2": "2nd person", "3": "3rd person"}
TENSE_NAMES = {
    "P": ("Present", "ongoing or unfolding action ('is doing / does')"),
    "I": ("Imperfect", "ongoing past action ('was doing')"),
    "F": ("Future", "expected future action ('will do')"),
    "A": ("Aorist", "whole/completed event ('did')"),
    "X": ("Perfect", "completed action with present state ('has done')"),
    "Y": ("Pluperfect", "completed action prior to past point ('had done')"),
}
VOICE_NAMES = {
    "A": ("Active", "subject performs the action"),
    "M": ("Middle", "subject acts with self-involvement or deponent sense"),
    "P": ("Passive", "subject receives the action"),
}
MOOD_NAMES = {
    "I": ("Indicative", "statement of fact or direct question"),
    "D": ("Imperative", "direct command or appeal"),
    "S": ("Subjunctive", "contingency, purpose (ἵνα), or exhortation"),
    "O": ("Optative", "wish or remote possibility"),
    "N": ("Infinitive", "verbal noun ('to ...')"),
    "P": ("Participle", "verbal adjective ('...ing / having ...')"),
}
CASE_NAMES = {
    "N": ("Nominative", "subject or predicate complement ('who/what')"),
    "G": ("Genitive", "source, possession, or 'of / from' relation"),
    "D": ("Dative", "indirect object, location, or means ('to / in / by')"),
    "A": ("Accusative", "direct object or motion toward"),
    "V": ("Vocative", "direct address"),
}
NUMBER_NAMES = {"S": "Singular", "P": "Plural"}
GENDER_NAMES = {"M": "Masculine", "F": "Feminine", "N": "Neuter"}
DEGREE_NAMES = {"C": "Comparative", "S": "Superlative"}


@dataclass(frozen=True)
class MorphExplanation:
    pos_name: str
    short_parse: str
    english_notes: list[str]


def decode_morphgnt(pos: str, parse8: str) -> MorphExplanation:
    """Decode MorphGNT POS + 8-slot parse tag into clear English for learners."""
    pos_label = POS_NAMES.get(pos, pos)
    p = (parse8 or "--------").ljust(8, "-")
    person, tense, voice, mood, case, number, gender, degree = p[:8]

    parts: list[str] = [pos_label]
    notes: list[str] = []

    if person in PERSON_NAMES:
        parts.append(PERSON_NAMES[person])
    if tense in TENSE_NAMES:
        t_name, t_desc = TENSE_NAMES[tense]
        parts.append(t_name)
        notes.append(f"Tense/Aspect — {t_name}: {t_desc}.")
    if voice in VOICE_NAMES:
        v_name, v_desc = VOICE_NAMES[voice]
        parts.append(v_name)
        notes.append(f"Voice — {v_name}: {v_desc}.")
    if mood in MOOD_NAMES:
        m_name, m_desc = MOOD_NAMES[mood]
        parts.append(m_name)
        notes.append(f"Mood — {m_name}: {m_desc}.")
    if case in CASE_NAMES:
        c_name, c_desc = CASE_NAMES[case]
        parts.append(c_name)
        notes.append(f"Case — {c_name}: {c_desc}.")
    if number in NUMBER_NAMES:
        parts.append(NUMBER_NAMES[number])
    if gender in GENDER_NAMES:
        parts.append(GENDER_NAMES[gender])
    if degree in DEGREE_NAMES:
        parts.append(DEGREE_NAMES[degree])

    if not notes:
        if pos == "P-":
            notes.append("Preposition: governs the case of the noun phrase that follows it.")
        elif pos == "C-":
            notes.append("Conjunction: links clauses, phrases, or parallel words in cadence.")
        elif pos == "D-":
            notes.append("Adverb: modifies a verb, adjective, or clause (indeclinable).")
        elif pos == "X-":
            notes.append("Particle: shapes discourse tone, emphasis, or logical flow.")

    return MorphExplanation(
        pos_name=pos_label,
        short_parse=" · ".join(parts),
        english_notes=notes,
    )


# Letter-level Koine pronunciation hints for English speakers
LETTER_KOINE_HINTS: dict[str, tuple[str, str, str]] = {
    "α": ("alpha", "ah", "Open 'a' as in 'father'."),
    "β": ("beta", "v / b", "Bilabial fricative [v] in Koine (voiced [b] in Classical Attic)."),
    "γ": ("gamma", "g / gh", "Soft 'g' (or 'ng' before γ, κ, ξ, χ as in ἄγγελος)."),
    "δ": ("delta", "dh / d", "Voiced 'th' as in 'this' in Koine ([d] in Classical Attic)."),
    "ε": ("epsilon", "eh", "Short crisp 'e' as in 'met'."),
    "ζ": ("zeta", "z / zd", "Voiced 'z' as in 'wisdom'."),
    "η": ("eta", "ay / ē", "Long mid-front vowel like 'they' (moving toward 'ee' in late Koine)."),
    "θ": ("theta", "th", "Unvoiced 'th' as in 'thin' (aspirated [tʰ] in Classical Attic)."),
    "ι": ("iota", "ee / i", "Pure 'ee' as in 'machine' or short 'i' as in 'sit'."),
    "κ": ("kappa", "k", "Unaspirated 'k' as in 'skill'."),
    "λ": ("lambda", "l", "Clear liquid 'l' as in 'light' (λόγος)."),
    "μ": ("mu", "m", "Bilabial 'm' as in 'measure'."),
    "ν": ("nu", "n", "Dental 'n' as in 'now' (movable -ν often ends 3rd-person verbs/datives)."),
    "ξ": ("xi", "ks", "Double consonant [ks] as in 'axis' (velar + σ)."),
    "ο": ("omicron", "o", "Short rounded 'o' as in 'not /ought'."),
    "π": ("pi", "p", "Unaspirated 'p' as in 'spin'."),
    "ρ": ("rho", "r", "Tapped or trilled 'r' (word-initial ῥ carries rough breathing 'rh')."),
    "σ": ("sigma", "s", "Medial/initial 's' (written ς at the end of a word)."),
    "ς": ("final sigma", "s", "Word-final form of sigma (e.g. λόγος)."),
    "τ": ("tau", "t", "Unaspirated 't' as in 'stop'."),
    "υ": ("upsilon", "ü / y", "Front rounded 'ü' (like French 'tu' or German 'über')."),
    "φ": ("phi", "ph / f", "Labial fricative 'f' in Koine (aspirated [pʰ] in Classical Attic)."),
    "χ": ("chi", "kh", "Velar fricative 'ch' as in Scottish 'loch'."),
    "ψ": ("psi", "ps", "Double consonant [ps] as in 'lapse' (labial + σ)."),
    "ω": ("omega", "ō", "Long open-mid 'o' as in 'more / awe'."),
}

DIACRITIC_NOTES: dict[int, tuple[str, str, str]] = {
    0x0313: (
        "Smooth Breathing (ψιλή)",
        "KP_/",
        "Marks an initial vowel with NO [h] aspiration (e.g. ἐν = 'en').",
    ),
    0x0314: (
        "Rough Breathing (δασεῖα)",
        "KP_*",
        "Pronounced with a clear initial [h-] sound (e.g. ὁ = 'ho', ἦν vs ἕν).",
    ),
    0x0301: (
        "Acute Accent (ὀξεῖα)",
        "KP_6",
        "Primary stress in Koine (rising pitch in Classical Attic).",
    ),
    0x0300: (
        "Grave Accent (βαρεῖα)",
        "KP_4",
        "Final-syllable acute softened before another accented word in flow.",
    ),
    0x0342: (
        "Circumflex Accent (περισπωμένη)",
        "KP_8",
        "Placed only on long vowels/diphthongs; rise-fall contour in Attic, stress in Koine.",
    ),
    0x0345: (
        "Iota Subscript (ὑπογεγραμμένη)",
        "KP_2",
        "Silent in Koine; crucial grammatical marker (especially Dative Singular ᾳ, ῃ, ῳ).",
    ),
    0x0308: (
        "Diaeresis (διαλυτικά)",
        "KP_5",
        "Pronounce vowel separately rather than merging into a diphthong (e.g. Ἠσαΐας).",
    ),
}


def analyze_greek_char(ch: str) -> dict[str, object]:
    """Return English phonetic & diacritic breakdown for a single Greek character."""
    nfc = unicodedata.normalize("NFC", ch)
    nfd = unicodedata.normalize("NFD", nfc)
    base = nfd[0].lower() if nfd else ch.lower()
    letter_name, sound_cue, sound_desc = LETTER_KOINE_HINTS.get(
        base, (unicodedata.name(nfc, "Greek character").lower(), nfc, "Greek punctuation or mark.")
    )
    marks: list[tuple[str, str, str]] = []
    for c in nfd[1:]:
        info = DIACRITIC_NOTES.get(ord(c))
        if info is not None:
            marks.append(info)
    return {
        "glyph": nfc,
        "codepoint": f"U+{ord(nfc[0]):04X}",
        "base": base,
        "letter_name": letter_name,
        "sound_cue": sound_cue,
        "sound_desc": sound_desc,
        "marks": marks,
    }


def analyze_word_diacritics(word: str) -> list[tuple[str, str, str]]:
    """Collect unique diacritic explanations present in a Greek word."""
    seen: set[int] = set()
    out: list[tuple[str, str, str]] = []
    for ch in unicodedata.normalize("NFD", word):
        cp = ord(ch)
        if cp in DIACRITIC_NOTES and cp not in seen:
            seen.add(cp)
            out.append(DIACRITIC_NOTES[cp])
    return out


def transliterate_koine(word: str) -> str:
    """Produce a readable English Koine pronunciation guide for a Greek word."""
    clean = "".join(
        ch for ch in unicodedata.normalize("NFC", word)
        if ch.isalpha() or "\u0300" <= ch <= "\u036f" or "\u1f00" <= ch <= "\u1fff"
    )
    if not clean:
        return ""
    nfd = unicodedata.normalize("NFD", clean.lower())
    has_rough = "\u0314" in nfd
    # Strip combining marks except keep diaeresis awareness via simple bigram pass
    letters: list[tuple[str, set[int]]] = []
    for ch in clean.lower():
        decomp = unicodedata.normalize("NFD", ch)
        b = decomp[0]
        marks = {ord(m) for m in decomp[1:]}
        if b.isalpha():
            letters.append((b, marks))

    out: list[str] = []
    i = 0
    while i < len(letters):
        b, marks = letters[i]
        stressed = bool(marks & {0x0301, 0x0342, 0x0300})
        nxt = letters[i + 1][0] if i + 1 < len(letters) else ""
        nxt_marks = letters[i + 1][1] if i + 1 < len(letters) else set()
        nxt_dia = 0x0308 in nxt_marks

        # Common diphthongs (unless diaeresis on 2nd vowel)
        pair = b + nxt
        if nxt and not nxt_dia and pair in {"ου", "ει", "οι", "αι", "αυ", "ευ", "υι"}:
            both_marks = marks | nxt_marks
            pair_stress = bool(both_marks & {0x0301, 0x0342, 0x0300})
            after = letters[i + 2][0] if i + 2 < len(letters) else ""
            voiceless = after in {"θ", "κ", "ξ", "π", "σ", "ς", "τ", "φ", "χ", "ψ", ""}
            if pair == "ου":
                seg = "oo"
            elif pair in {"ει", "οι", "υι"}:
                seg = "ee" if pair != "οι" else "oi"
            elif pair == "αι":
                seg = "ai"
            elif pair == "αυ":
                seg = "af" if voiceless else "av"
            else:  # ευ
                seg = "ef" if voiceless else "ev"
            if i == 0 and (0x0314 in both_marks):
                seg = "h" + seg
            out.append(seg.upper() if pair_stress and len(letters) > 2 else seg)
            i += 2
            continue

        # Gamma nasal before velars
        if b == "γ" and nxt in {"γ", "κ", "ξ", "χ"}:
            out.append("n")
            i += 1
            continue

        table = {
            "α": "a", "β": "v", "γ": "g", "δ": "dh", "ε": "e", "ζ": "z",
            "η": "ē", "θ": "th", "ι": "i", "κ": "k", "λ": "l", "μ": "m",
            "ν": "n", "ξ": "x", "ο": "o", "π": "p", "ρ": "r", "σ": "s",
            "ς": "s", "τ": "t", "υ": "y", "φ": "ph", "χ": "kh", "ψ": "ps",
            "ω": "ō",
        }
        seg = table.get(b, b)
        if i == 0 and has_rough and b in "αεηιουωρ":
            seg = ("rh" if b == "ρ" else "h" + seg)
        if stressed and len(letters) > 2:
            seg = seg.upper()
        out.append(seg)
        i += 1

    return "-".join(out) if len(out) <= 1 else "".join(out)


DEFAULT_STUDY_CARDS: list[dict[str, str]] = [
    {
        "kind": "ACCENT · KP_6",
        "greek": "ὀξεῖα (´) — λόγος, θεός",
        "title": "Acute Accent — KP_6 (Right)",
        "cue": "Primary spoken stress in Koine; rising pitch in Classical Attic.",
        "detail": (
            "Appears on any of the last three syllables (ultima, penult, antepenult). "
            "In John 1:1 (ὁ λόγος), stress lands cleanly on ΛΟ-γος."
        ),
        "speak": "λόγος",
    },
    {
        "kind": "ACCENT · KP_4",
        "greek": "βαρεῖα (`) — πρὸς τὸν θεόν",
        "title": "Grave Accent — KP_4 (Left)",
        "cue": "Replaces a word-final acute when another word follows without punctuation.",
        "detail": (
            "Compare θεός. (before a period: acute) vs καὶ θεὸς ἦν (in uninterrupted cadence: grave). "
            "The punctuation and accent together mark phrase cadence."
        ),
        "speak": "πρὸς τὸν θεόν",
    },
    {
        "kind": "ACCENT · KP_8",
        "greek": "περισπωμένη (˜) — ἦν, φῶς, αὐτοῦ",
        "title": "Circumflex Accent — KP_8 (Up)",
        "cue": "Occurs only on naturally long vowels or diphthongs (final two syllables).",
        "detail": (
            "Often distinguishes grammatical forms at a glance: e.g. genitive singular αὐτοῦ ('of him') "
            "or contracted verbs and nouns like φῶς ('light')."
        ),
        "speak": "φῶς",
    },
    {
        "kind": "SUBSCRIPT · KP_2",
        "greek": "ὑπογεγραμμένη (ᾳ ῃ ῳ) — ἐν ἀρχῇ, ἐν αὐτῷ",
        "title": "Iota Subscript — KP_2 (Down)",
        "cue": "Silent in Koine, but essential dative & subjunctive visual landmark.",
        "detail": (
            "Written beneath long vowels α, η, ω -> ᾳ, ῃ, ῳ. Whenever you see ἐν + ῇ or ῷ "
            "(ἐν ἀρχῇ, ἐν αὐτῷ), recognize the Dative Singular immediately."
        ),
        "speak": "ἐν ἀρχῇ",
    },
    {
        "kind": "BREATHING · KP_*",
        "greek": "δασεῖα (ἁ) vs ψιλή (ἀ) — ὁ, ἦν vs ἐν",
        "title": "Rough (KP_*) vs Smooth (KP_/) Breathing",
        "cue": "Every vowel-initial Greek word carries either smooth (no h) or rough ([h-]) breathing.",
        "detail": (
            "Rough breathing (KP_*, curved like 'c' opening right: ὁ, ἡ, οὗτος, ἕν = 'hen' [one]) "
            "is pronounced with [h-]. Smooth breathing (KP_/, curved like ')': ἐν = 'en', ἦν = 'ēn' [was]) has no [h]."
        ),
        "speak": "ὁ λόγος",
    },
]

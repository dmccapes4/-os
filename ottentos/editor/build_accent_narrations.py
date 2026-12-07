#!/usr/bin/env python3
"""Build rules/accent_narrations.jsonl and synthesize ElevenLabs WAVs for all 15 Ottentos accent variations."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import requests

from audio_and_llm import ELEVEN_MODEL_ID, ELEVEN_VOICE_ID, load_elevenlabs_key

EDITOR_DIR = Path(__file__).resolve().parent
OUT_JSONL = EDITOR_DIR / "rules" / "accent_narrations.jsonl"
ACCENT_AUDIO_DIR = EDITOR_DIR / "audio_accents"

ACCENT_VARIATIONS = [
    {
        "id": "accent_01_acute",
        "title": "Acute (ὀξεῖα · ´) —KP_6",
        "headword": "λόγος (ό · ά · ή)",
        "keypad": "KP_6 (or KP_Right in Preview)",
        "sound_cue": "Rising high pitch in Attic (LÓ-gos); primary dynamic stress in Koine.",
        "greek_sentence": "Ἐν ἀρχῇ ἦν ὁ λόγος.",
        "sentence_translation": "In the beginning was the Word (logos).",
        "grammar_ancient": (
            "In 5th-century BCE Attic Greek, the oxeia raises vocal pitch roughly a musical fifth on the accented mora. "
            "Finite verbs accent recessively as far back as the ultima's length permits (e.g., λύομεν vs. λυόμεθα), while noun stem accents "
            "distinguish minimal lexical pairs such as νόμος ('custom, law') versus νομός ('pasture, district') and interrogative τίς ('who?') versus enclitic τις ('someone')."
        ),
        "grammar_koine": (
            "By the 1st century CE in Koine Greek, musical pitch shifted into dynamic expiratory stress (louder, slightly longer syllable), "
            "while keeping the exact written placement inherited from Alexandrian orthography to disambiguate homographs, verb tenses, and interrogatives."
        ),
        "narration_script": (
            "Acute accent, oxeia: λόγος, ἀγάπη. "
            "Hear the stressed rise on the vowel: λόγος. "
            "In a sentence: Ἐν ἀρχῇ ἦν ὁ λόγος. In the beginning was the word. "
            "In Ancient Attic Greek, the acute raised vocal pitch by about a fifth and distinguished pairs like νόμος, law, from νομός, pasture, or τίς, who, from τις, someone. "
            "In Koine Greek, pitch became dynamic syllable stress while preserving those exact grammatical distinctions."
        ),
    },
    {
        "id": "accent_02_grave",
        "title": "Grave (βαρεῖα · `) — KP_4",
        "headword": "πρὸς τὸν θεὸν (ὸ · ὰ)",
        "keypad": "KP_4 (or KP_Left in Preview)",
        "sound_cue": "Leveled/lowered final pitch in connected speech before a non-enclitic word.",
        "greek_sentence": "καὶ ὁ λόγος ἦν πρὸς τὸν θεόν, καὶ θεὸς ἦν ὁ λόγος.",
        "sentence_translation": "And the Word was toward God, and God was the Word.",
        "grammar_ancient": (
            "The bareia only ever replaces an acute on the final syllable (oxytone) when another non-enclitic word immediately follows without punctuation pause. "
            "Phonetically in Attic, it prevented a full pitch spike at word end so continuous speech flowed smoothly into the next word (sandhi), "
            "except on interrogative τίς/τί, which always keeps its acute."
        ),
        "grammar_koine": (
            "In Koine manuscripts and editions, the grave functions as a phrasing and clause-boundary signal: θεὸς ἦν shows continuous syntactic flow with no pause, "
            "whereas θεόν before a comma or period reverts to the acute because a breath pause follows."
        ),
        "narration_script": (
            "Grave accent, bareia: πρὸς τὸν θεὸν. "
            "Notice how θεός becomes θεὸς inside a phrase: καὶ θεὸς ἦν ὁ λόγος. "
            "In Ancient Greek, an acute on the final syllable softened into a grave whenever another word followed without a pause, preventing a sharp pitch jump. "
            "In Koine Greek, the grave marks continuous phrasing across words, reverting to an acute only before punctuation or an enclitic."
        ),
    },
    {
        "id": "accent_03_circumflex",
        "title": "Circumflex (περισπωμένη · ῀) — KP_8",
        "headword": "φῶς · τῆς γῆς (ῶ · ῆ · ᾶ)",
        "keypad": "KP_8 (or KP_Up in Preview; no-op on short ε, ο)",
        "sound_cue": "Rising-then-falling two-mora contour on long vowels or diphthongs (FÔ-s).",
        "greek_sentence": "τὸ φῶς ἐν τῇ σκοτίᾳ φαίνει.",
        "sentence_translation": "The light shines in the darkness.",
        "grammar_ancient": (
            "Restricted strictly to naturally long vowels (ᾱ, η, ῑ, ῡ, ω) and diphthongs—never legal on short ε or ο. "
            "In Attic, the first mora carried high pitch and the second mora fell back down within the same long vowel. "
            "Grammatically it marks vowel contraction (τιμάω → τιμῶ, φιλέεις → φιλεῖς) and oblique genitive/dative endings of the first and second declensions (τῆς γῆς, τοῦ θεοῦ)."
        ),
        "grammar_koine": (
            "Even as vowel length leveled out in spoken Koine, the circumflex remained indispensable grammar on the page: "
            "it distinguishes contracted futures like μενῶ ('I will remain') from presents, and genitive singular θεοῦ from other inflectional endings."
        ),
        "narration_script": (
            "Circumflex accent, perispomene: φῶς, τῆς γῆς. "
            "In a sentence: τὸ φῶς ἐν τῇ σκοτίᾳ φαίνει. The light shines in the darkness. "
            "In Ancient Greek, the circumflex arched up on the first half of a long vowel and fell on the second half, and is never legal on short epsilon or omicron. "
            "In both Ancient and Koine Greek, it reveals vowel contractions like φιλεῖς and marks genitive, dative, and contracted future forms."
        ),
    },
    {
        "id": "accent_04_smooth",
        "title": "Smooth Breathing (ψιλή · ᾿) — KP_Divide",
        "headword": "ἐν · ἀρχῇ (ἐ · ἀ · ὀ)",
        "keypad": "KP_Divide (/)",
        "sound_cue": "Clean vocalic/glottal vowel onset with zero [h] aspiration ('en', 'ar-khe').",
        "greek_sentence": "Ἐν ἀρχῇ ἐποίησεν ὁ θεὸς τὸν οὐρανόν.",
        "sentence_translation": "In the beginning God made the heaven.",
        "grammar_ancient": (
            "Every word-initial vowel or diphthong in Greek must declare its onset. Smooth breathing (psile) marks absence of initial [h] aspiration. "
            "Before elision, a smooth-breathing word leaves a preceding stop unaspirated: κατ' ἐμέ (from κατά + ἐμέ, keeping tau rather than theta)."
        ),
        "grammar_koine": (
            "In Koine Greek, psile continues to govern consonant sandhi at elision boundaries (ἀπ' αὐτοῦ vs. ἀφ' ἡμῶν) and separates smooth-initial prepositions "
            "like ἐν ('in') and εἰς ('into') from rough-initial roots like εἷς / ἕν ('one'). Word-initial upsilon never takes smooth breathing."
        ),
        "narration_script": (
            "Smooth breathing, psile: ἐν, ἀρχῇ, οὐρανόν. "
            "Clean vowel onset with no h sound: Ἐν ἀρχῇ ἐποίησεν ὁ θεὸς τὸν οὐρανόν. "
            "In Ancient and Koine Greek, smooth breathing marks an unaspirated vowel start, keeping preceding consonants unaspirated in elisions like κατ' ἐμέ, "
            "and distinguishing ἐν, in, from rough-breathing forms of one, ἕν."
        ),
    },
    {
        "id": "accent_05_rough",
        "title": "Rough Breathing (δασεῖα · ῾) — KP_Multiply",
        "headword": "ὁδός · ὑπέρ · ῥῆμα (ὁ · ὑ · ῥ)",
        "keypad": "KP_Multiply (*)",
        "sound_cue": "Aspirated [h] onset ('ho-DOS', 'hu-PER', voiceless/trilled 'rhē-ma').",
        "greek_sentence": "Ἐγώ εἰμι ἡ ὁδὸς καὶ ἡ ἀλήθεια καὶ ἡ ζωή.",
        "sentence_translation": "I am the way and the truth and the life.",
        "grammar_ancient": (
            "Descended from archaic Heta (Ͱ), daseia adds a true voiceless glottal fricative [h] before an initial vowel (and always appears on word-initial upsilon and rho: ὑπέρ, ῥῆμα). "
            "It aspirates preceding plain stops across word/prefix boundaries: κατά + ὁδός → κάθοδος, ἐπ' + ἡμέραν → ἐφήμερος."
        ),
        "grammar_koine": (
            "Early Hellenistic Koine retained initial [h] (attested by aspirated spellings like καθ' ἡμέραν and Latin transcriptions historia, rhetor), "
            "gradually weakening in late popular Koine while remaining essential to distinguish the feminine article ἡ ('the') and relative pronouns ὅς/ἥ from smooth counterparts."
        ),
        "narration_script": (
            "Rough breathing, daseia: ὁδός, ἀλήθεια, ὑπέρ, ῥῆμα. "
            "Hear the initial aspiration: ἡ ὁδός. In a sentence: Ἐγώ εἰμι ἡ ὁδὸς καὶ ἡ ἀλήθεια καὶ ἡ ζωή. "
            "In Ancient Greek, daseia pronounced a crisp initial h sound, always required on initial upsilon and rho, and turned preceding tau or pi into theta or phi, as in καθ' ἡμέραν. "
            "In Koine, it marks articles like ὁ and ἡ and relative pronouns."
        ),
    },
    {
        "id": "accent_06_diaeresis",
        "title": "Diaeresis (διαλυτικά · ¨) — KP_5",
        "headword": "Μωϋσῆς · προϋπάρχω (ϋ · ϊ)",
        "keypad": "KP_5 (or KP_Begin in Preview; ι and υ only)",
        "sound_cue": "Syllable separator: ι or υ begins its own distinct vowel syllable ('Mō-u-sês').",
        "greek_sentence": "ὁ νόμος διὰ Μωϋσέως ἐδόθη.",
        "sentence_translation": "The law was given through Moses.",
        "grammar_ancient": (
            "Placed exclusively over ι or υ when preceded by another vowel so the reader pronounces two separate syllables (hiatus) instead of merging them into a single diphthong. "
            "In Ottentos, diaeresis occupies the third onset column beside smooth and rough breathing because it governs how the syllable begins."
        ),
        "grammar_koine": (
            "Very frequent in Koine Greek both across compound verb prefixes (προϋπάρχω, 'pre-exist') and in Hebrew/Semitic proper names transcribed into the Septuagint and New Testament, "
            "such as Μωϋσῆς (Mo-u-ses) and Γεννησαρέτ / Βηθσαϊδά."
        ),
        "narration_script": (
            "Diaeresis, dialytika: Μωϋσῆς, προϋπάρχω. "
            "Two distinct vowel syllables instead of a diphthong: Μω-ϋ-σῆς. "
            "In a sentence: ὁ νόμος διὰ Μωϋσέως ἐδόθη. The law was given through Moses. "
            "In both Ancient and Koine Greek, diaeresis on iota or upsilon tells you the vowel starts a fresh syllable, common in prefixed verbs and Semitic names in Koine."
        ),
    },
    {
        "id": "accent_07_smooth_acute",
        "title": "Smooth + Acute (ἄ · ἤ · ἔ · ὄ) — KP_/ + KP_6",
        "headword": "ἄνθρωπος · ἔργον",
        "keypad": "KP_Divide (/) + KP_6",
        "sound_cue": "Clean non-aspirated vowel start + rising/stressed accent ('ÁN-thrō-pos').",
        "greek_sentence": "Ἐγένετο ἄνθρωπος ἀπεσταλμένος παρὰ θεοῦ.",
        "sentence_translation": "There came a man sent from God.",
        "grammar_ancient": (
            "Combines unaspirated onset (psile) with high pitch (oxeia) on an initial accented vowel, or on the second vowel of an initial diphthong (εὔνοια, αὔριον). "
            "Common on proparoxytone nouns (ἄνθρωπος) and augmented past-tense verbs where the syllabic augment ἐ- takes the recessive accent (ἔλαβεν, ἔλεγεν)."
        ),
        "grammar_koine": (
            "In Koine narrative prose, smooth-plus-acute is the signature opening mark of third-person past action verbs with syllabic augment—ἔλεγεν ('he was saying'), "
            "ἔδωκεν ('he gave'), ἤκουσεν ('he heard')."
        ),
        "narration_script": (
            "Smooth breathing with acute: ἄνθρωπος, ἔδωκεν, ἤκουσεν. "
            "Clean vowel start with immediate stress: ἄνθρωπος. "
            "In a sentence: Ἐγένετο ἄνθρωπος ἀπεσταλμένος παρὰ θεοῦ. "
            "In Ancient and Koine Greek, this combination constantly marks accented initial nouns and the past-tense augment on verbs like ἔλεγεν and ἤκουσεν."
        ),
    },
    {
        "id": "accent_08_smooth_grave",
        "title": "Smooth + Grave (ἂ · ἢ · ὂ) — KP_/ + KP_4",
        "headword": "ἢ · ἂν",
        "keypad": "KP_Divide (/) + KP_4",
        "sound_cue": "Clean vowel start + unpaused phrase-level pitch ('ē', 'an').",
        "greek_sentence": "τί γάρ ἐστιν εὐκοπώτερον, εἰπεῖν· ἀφέωνται, ἢ εἰπεῖν· ἔγειρε;",
        "sentence_translation": "For which is easier, to say 'your sins are forgiven,' or to say 'rise up'?",
        "grammar_ancient": (
            "Appears on monosyllabic smooth-breathing words whose acute drops to grave before the next word—above all the disjunctive/comparative conjunction ἢ ('or / than') "
            "and the modal particle ἄν → ἂν inside conditional and relative clauses."
        ),
        "grammar_koine": (
            "Crucial eye-saver in Koine Greek: ἢ (smooth + grave) always means 'or' or 'than', cleanly separating it from ἡ (rough, no accent: 'the'), "
            "ἥ (rough + acute: 'who/which'), and ἦ (smooth + circumflex: 'truly' or 'was')."
        ),
        "narration_script": (
            "Smooth breathing with grave: ἢ, ἂν. "
            "In a sentence: εἰπεῖν ἀφέωνται, ἢ εἰπεῖν ἔγειρε; To say forgiven, or to say rise up? "
            "In Ancient and Koine Greek, smooth plus grave instantly identifies single-syllable connectors in mid-phrase, especially ἢ meaning 'or' or 'than', "
            "distinguishing it at a glance from the feminine article ἡ."
        ),
    },
    {
        "id": "accent_09_smooth_circumflex",
        "title": "Smooth + Circumflex (ἆ · ἦ · ὦ · εἶ) — KP_/ + KP_8",
        "headword": "ἦν · εἶπεν",
        "keypad": "KP_Divide (/) + KP_8",
        "sound_cue": "Clean vowel start + rising-falling long contour ('ÊN', 'EÎ-pen').",
        "greek_sentence": "Οὗτος ἦν ἐν ἀρχῇ πρὸς τὸν θεόν.",
        "sentence_translation": "This one was in the beginning toward God.",
        "grammar_ancient": (
            "Combines unaspirated onset with a two-mora rising-falling contour on an initial long vowel or diphthong. "
            "Marks temporally augmented long initials such as ἦν (imperfect of εἰμί, 'was') and accented penult diphthongs on two-syllable short-ultima forms like εἶπεν ('said') and οἶκος ('house')."
        ),
        "grammar_koine": (
            "Appears on some of the highest-frequency words in the Greek New Testament: ἦν ('was'), εἶπεν ('said'), οἶδα ('I know'), and vocative ὦ."
        ),
        "narration_script": (
            "Smooth breathing with circumflex: ἦν, εἶπεν, οἶκος. "
            "In a sentence: Οὗτος ἦν ἐν ἀρχῇ πρὸς τὸν θεόν. This one was in the beginning toward God. "
            "Valid only on long vowels and diphthongs, it marks temporally lengthened past verbs like ἦν, was, and high-frequency stems like εἶπεν, said, and οἶδα, I know."
        ),
    },
    {
        "id": "accent_10_rough_acute",
        "title": "Rough + Acute (ἅ · ἥ · ὅ · ὕ · ὥ) — KP_* + KP_6",
        "headword": "ἅγιος · ὅτι · ὕδωρ",
        "keypad": "KP_Multiply (*) + KP_6",
        "sound_cue": "Aspirated [h] onset + sharp primary rise/stress ('HÁ-gi-os', 'HÓ-ti', 'HÚ-dōr').",
        "greek_sentence": "Ἅγιος, ἅγιος, ἅγιος κύριος.",
        "sentence_translation": "Holy, holy, holy is the Lord.",
        "grammar_ancient": (
            "Pairs initial [h] aspiration with high pitch on the opening syllable. Distinguishes relative/conjunctive ὅτι ('that / because') and indefinite relative ὅστις "
            "from unaspirated roots, and marks initial accented upsilon nouns like ὕδωρ ('water') and ὕβρις ('insolence')."
        ),
        "grammar_koine": (
            "Marks cornerstone Koine vocabulary—ἅγιος ('set apart, holy'), ὅτι ('that, because' or recitative quotation marker), ὥρα ('hour'), and ὕδωρ ('water')."
        ),
        "narration_script": (
            "Rough breathing with acute: ἅγιος, ὅτι, ὕδωρ. "
            "Aspirated h onset with strong stress: Ἅγιος, ἅγιος, ἅγιος. "
            "In Ancient and Koine Greek, rough plus acute marks aspirated initial stressed words like ἅγιος, holy, ὕδωρ, water, and the conjunction ὅτι, that or because."
        ),
    },
    {
        "id": "accent_11_rough_grave",
        "title": "Rough + Grave (ἃ · ἣ · ὃ · ὓ) — KP_* + KP_4",
        "headword": "ὃ · ἣν · ἃ",
        "keypad": "KP_Multiply (*) + KP_4",
        "sound_cue": "Aspirated [h] onset + mid-clause grave cadence ('ho', 'ha').",
        "greek_sentence": "ὃ γέγονεν ἐν αὐτῷ ζωὴ ἦν.",
        "sentence_translation": "That which has come into being in it was life.",
        "grammar_ancient": (
            "In Greek grammar, the definite article ὁ, ἡ, οἱ, αἱ is proclitic (unaccented), whereas the relative pronoun ὅς, ἥ, ὅ ('who, which, that which') carries an acute "
            "that flips to a grave (ὃ, ἣ, ἃ) inside a clause!"
        ),
        "grammar_koine": (
            "One of the sharpest grammatical disambiguators in Koine reading: ὁ (rough alone) is masculine 'the', whereas ὃ (rough + grave) is neuter relative pronoun 'that which'—"
            "the single grave stroke transforms an article into a relative clause opener."
        ),
        "narration_script": (
            "Rough breathing with grave: ὃ, ἣ, ἃ. "
            "In a sentence: ὃ γέγονεν ἐν αὐτῷ ζωὴ ἦν. That which came to be in it was life. "
            "Look closely at the grammar in both Ancient and Koine Greek: bare rough ὁ is the masculine article 'the', whereas rough plus grave ὃ is the neuter relative pronoun 'that which'."
        ),
    },
    {
        "id": "accent_12_rough_circumflex",
        "title": "Rough + Circumflex (ἇ · ἧ · ὧ · οὗ · ὗ) — KP_* + KP_8",
        "headword": "οὗτος · ἧς · ὧν",
        "keypad": "KP_Multiply (*) + KP_8",
        "sound_cue": "Aspirated [h] onset + long rising-falling arch ('HOÛ-tos', 'HÔN').",
        "greek_sentence": "οὗτος ἦλθεν εἰς μαρτυρίαν.",
        "sentence_translation": "This one came for a witness.",
        "grammar_ancient": (
            "Pairs initial [h] aspiration with a two-mora rising-falling contour on a long vowel or diphthong. "
            "Signature mark of the demonstrative οὗτος ('this'), oblique relative pronouns οὗ, ἧς, ὧν ('whose, of whom, where'), and initial upsilon long-penult words like ὗς."
        ),
        "grammar_koine": (
            "Ubiquitous in Koine syntax: οὗτος ('this one'), adverbial οὗ ('where'), genitive plural relative ὧν ('of whom/which'), and reflexive-possessive contrasts "
            "(compare αὐτοῦ smooth 'of him / just there' vs. αὑτοῦ rough 'of himself')."
        ),
        "narration_script": (
            "Rough breathing with circumflex: οὗτος, ἧς, ὧν. "
            "In a sentence: οὗτος ἦλθεν εἰς μαρτυρίαν. This one came for a witness. "
            "In Ancient and Koine Greek, rough plus circumflex marks demonstratives like οὗτος, relative genitives like ὧν, "
            "and distinguishes reflexive αὑτοῦ, of himself, from smooth αὐτοῦ."
        ),
    },
    {
        "id": "accent_13_diaeresis_acute",
        "title": "Diaeresis + Acute (ΐ · ΰ) — KP_5 + KP_6",
        "headword": "Ἠσαΐας · πραΰτης",
        "keypad": "KP_5 + KP_6 (or KP_Begin + KP_Right)",
        "sound_cue": "Syllable break + stressed pitch on ι or υ ('Ē-sa-Í-as', 'pra-Ú-tēs').",
        "greek_sentence": "καθὼς εἶπεν Ἠσαΐας ὁ προφήτης.",
        "sentence_translation": "Just as Isaiah the prophet said.",
        "grammar_ancient": (
            "Combines hiatus separation (diaeresis) with primary acute pitch on the separated ι or υ—for instance in poetic/Ionic forms like ἀΐδιος ('eternal', three syllables a-í-di-os) "
            "and abstract nouns in -ύτης built on -υ stems (πραΰτης, 'gentleness')."
        ),
        "grammar_koine": (
            "In Koine, dialytika-tonos (ΐ, ΰ) prevents vowel-pair collapse right on the stressed syllable of names like Ἠσαΐας (Isaiah) and virtues like πραΰτης ('meekness, gentleness')."
        ),
        "narration_script": (
            "Diaeresis with acute: Ἠσαΐας, πραΰτης, ἀΐδιος. "
            "Hear the separated stressed syllable: Ἠ-σα-ΐ-ας. "
            "In a sentence: καθὼς εἶπεν Ἠσαΐας ὁ προφήτης. Just as Isaiah the prophet said. "
            "Diaeresis splits iota or upsilon into its own syllable while the acute places the word's main accent directly on that vowel."
        ),
    },
    {
        "id": "accent_14_diaeresis_grave",
        "title": "Diaeresis + Grave (ῒ · ῢ) — KP_5 + KP_4",
        "headword": "πραῢς",
        "keypad": "KP_5 + KP_4 (or KP_Begin + KP_Left)",
        "sound_cue": "Syllable break on final oxytone ι/υ leveled to grave before the next word ('pra-ùs').",
        "greek_sentence": "πραῢς εἰμι καὶ ταπεινὸς τῇ καρδίᾳ.",
        "sentence_translation": "I am gentle and lowly in heart.",
        "grammar_ancient": (
            "Occurs when a word ends in an accented hiatus vowel (-ΐς or -ΰς, like πραΰς 'gentle') and is followed immediately by another non-enclitic word without punctuation: "
            "the oxytone acute regularly lowers to grave while keeping its diaeresis dots (πραῢς)."
        ),
        "grammar_koine": (
            "Appears notably in Matthew 11:29 and 21:5 (πραῢς εἰμι / πραῢς καὶ ἐπιβεβηκώς), uniting hiatus syllabification (α-υ as two syllables) with connected-speech grave phrasing."
        ),
        "narration_script": (
            "Diaeresis with grave: πραῢς. "
            "Two syllables, pra-us, flowing straight into the next word: πραῢς εἰμι καὶ ταπεινὸς τῇ καρδίᾳ. I am gentle and lowly in heart. "
            "When an oxytone word like πραΰς stands inside a continuous clause without an enclitic pause, its acute softens into a grave right between the diaeresis dots."
        ),
    },
    {
        "id": "accent_15_iota_subscript",
        "title": "Iota Subscript (ὑπογεγραμμένη · ᾳ ῃ ῳ · ῇ ᾧ) — KP_2",
        "headword": "ἀρχῇ · τῷ λόγῳ · ᾧ",
        "keypad": "KP_2 (or KP_Down in Preview; stacks on α, η, ω)",
        "sound_cue": "Long diphthong off-glide [āi, ēi, ōi] in Classical Attic; silent grammatical case/mood marker in Koine.",
        "greek_sentence": "ἐν αὐτῷ ζωὴ ἦν, καὶ ἡ ζωὴ ἦν τὸ φῶς τῶν ἀνθρώπων.",
        "sentence_translation": "In him (or in it) was life, and the life was the light of men.",
        "grammar_ancient": (
            "Originally written on the line (iota adscript: ΑΙ, ΗΙ, ΩΙ) and pronounced in 5th-century Attic as true long diphthongs [aːi̯, ɛːi̯, ɔːi̯]. "
            "Orthogonal in Ottentos: KP_2 stacks cleanly onto Series 1 (ῇ, ῷ), Series 2 (ᾐ, ᾠ), or any 3×3 cell (ᾕ, ᾧ)."
        ),
        "grammar_koine": (
            "By the 1st century CE the [i] glide had fallen silent in speech, making iota subscript pure grammatical precision on the page: "
            "it marks the dative singular across first and second declensions (ἐν ἀρχῇ, ἐν αὐτῷ, τῷ λόγῳ — 'in, with, to, for') and active/middle subjunctive verb endings (λύῃ, ποιῆτε → ποιῇ)."
        ),
        "narration_script": (
            "Iota subscript, hypogegrammene: ἀρχῇ, τῷ λόγῳ, ἐν αὐτῷ. "
            "In a sentence: ἐν αὐτῷ ζωὴ ἦν. In it was life. "
            "In Classical Attic, long alpha, eta, and omega with iota were pronounced as long diphthongs and written on the line. "
            "By the Koine period, the iota became silent in speech, serving as a vital grammatical marker of the dative singular case—meaning in, by, or for—and of the subjunctive mood."
        ),
    },
]


def main() -> None:
    key = load_elevenlabs_key()
    if not key:
        raise SystemExit("Missing ELEVENLABS_API_KEY")

    ACCENT_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSONL.parent.mkdir(parents=True, exist_ok=True)

    rows_out: list[dict] = []
    for idx, item in enumerate(ACCENT_VARIATIONS, 1):
        wav_rel = f"audio_accents/{item['id']}.wav"
        wav_path = EDITOR_DIR / wav_rel
        if not wav_path.exists() or wav_path.stat().st_size < 2000:
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVEN_VOICE_ID}?output_format=mp3_44100_128"
            payload = {
                "text": item["narration_script"],
                "model_id": ELEVEN_MODEL_ID,
                "voice_settings": {
                    "stability": 0.54,
                    "similarity_boost": 0.78,
                    "style": 0.14,
                    "use_speaker_boost": True,
                    "speed": 0.90,
                },
            }
            resp = requests.post(
                url,
                headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
                json=payload,
                timeout=75,
            )
            if resp.status_code != 200:
                raise SystemExit(f"ElevenLabs HTTP {resp.status_code} on {item['id']}: {resp.text[:200]}")
            tmp_mp3 = wav_path.with_suffix(".mp3")
            tmp_mp3.write_bytes(resp.content)
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(tmp_mp3), "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(wav_path)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            tmp_mp3.unlink(missing_ok=True)
            print(f"[{idx:02d}/15] Generated {wav_rel} ({wav_path.stat().st_size // 1024} KB)")
        else:
            print(f"[{idx:02d}/15] Cached    {wav_rel} ({wav_path.stat().st_size // 1024} KB)")

        row = dict(item)
        row["eleven_wav"] = wav_rel
        rows_out.append(row)

    with OUT_JSONL.open("w", encoding="utf-8") as f:
        for r in rows_out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Wrote {OUT_JSONL} ({len(rows_out)} accent variation narrations)")


if __name__ == "__main__":
    main()

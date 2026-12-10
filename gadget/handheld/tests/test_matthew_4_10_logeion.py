from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

HANDHELD_DIR = Path(__file__).resolve().parents[1]
READER_DIR = HANDHELD_DIR / "reader"
for p in (HANDHELD_DIR, READER_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from audio import KoineAudioPlayer  # noqa: E402
from load_matthew_4_10 import (  # noqa: E402
    MATTHEW_4_10_GREEKBIBLE,
    MATTHEW_4_10_TOKENS,
    write_matthew_4_10_passages,
)
from logeion_sync import clean_greek_token, grave_to_acute, html_to_plain  # noqa: E402
from sync_client import ReaderStore  # noqa: E402


class TestMatthew410AndLogeion(unittest.TestCase):
    def test_greekbible_matthew_4_10_exact_surface_and_punctuation(self) -> None:
        surfaces = [t[2] for t in MATTHEW_4_10_TOKENS]
        self.assertEqual(len(surfaces), 18)
        self.assertEqual(surfaces[4], "Ἰησοῦς,")
        self.assertEqual(surfaces[5], "Ὕπαγε,")
        self.assertEqual(surfaces[6], "Σατανᾶ·")
        self.assertEqual(surfaces[8], "γάρ,")
        self.assertEqual(surfaces[9], "Κύριον")
        self.assertEqual(surfaces[17], "λατρεύσεις.")
        joined = " ".join(surfaces)
        self.assertEqual(joined, MATTHEW_4_10_GREEKBIBLE)
        self.assertNotIn("⸀", joined)

    def test_logeion_sqlite_roundtrip_and_grave_lookup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = ReaderStore(Path(tmp))
            write_matthew_4_10_passages(store)
            doc = store.load_passage("00_matthew_04_10")
            self.assertIsNotNone(doc)
            assert doc is not None
            self.assertEqual(doc.title_en, "Matthew 4:10")
            self.assertEqual(len(doc.verses[0]["tokens"]), 18)

            sample_entry = {
                "word": "Ὕπαγε",
                "lemma": "ὑπάγω",
                "url": "https://logeion.uchicago.edu/%E1%BD%91%CF%80%CE%AC%CE%B3%CF%89",
                "retrieved_at": "2026-12-10T00:00:00Z",
                "parses": [{"lemma": "ὑπάγω", "parse": "present active imperative - 2nd person singular"}],
                "shortdefs": ["ὑπάγω, to lead"],
                "dictionaries": [
                    {
                        "dictionary": "LSJ",
                        "lemma": "ὑπάγω",
                        "text": html_to_plain("<p><b>ὑπάγω</b>, A. trans., lead or bring under<br>B. intr., go away</p>"),
                    }
                ],
            }
            store.upsert_logeion(sample_entry, extra_keys=["Ὕπαγε"])
            hit = store.lookup_logeion("Ὕπαγε,", "ὑπάγω")
            self.assertIsNotNone(hit)
            assert hit is not None
            self.assertEqual(hit["lemma"], "ὑπάγω")
            self.assertIn("lead or bring under", hit["dictionaries"][0]["text"])

            self.assertEqual(clean_greek_token("⸀Ὕπαγε,"), "Ὕπαγε")
            self.assertEqual(grave_to_acute("τὸν"), "τόν")
            self.assertEqual(grave_to_acute("καὶ"), "καί")

    def test_audio_cached_clip_resolves_full_verse_and_punctuated_words(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            audio_dir = Path(tmp)
            player = KoineAudioPlayer(audio_dir)

            verse_mp3 = audio_dir / f"{KoineAudioPlayer.clip_digest(MATTHEW_4_10_GREEKBIBLE)}.mp3"
            verse_mp3.write_bytes(b"ID3fake_mp3_verse")
            self.assertEqual(player.cached_clip_for(MATTHEW_4_10_GREEKBIBLE), verse_mp3)

            word_mp3 = audio_dir / f"{KoineAudioPlayer.clip_digest('Ὕπαγε')}.mp3"
            word_mp3.write_bytes(b"ID3fake_mp3_word")
            self.assertEqual(player.cached_clip_for("Ὕπαγε,", lemma="ὑπάγω"), word_mp3)


if __name__ == "__main__":
    unittest.main()

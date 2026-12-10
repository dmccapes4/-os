from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

HANDHELD_DIR = Path(__file__).resolve().parents[1]
READER_DIR = HANDHELD_DIR / "reader"
for _p in (HANDHELD_DIR, READER_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from ggsd_sync import parse_ggsd_runs_html, parse_verse_ref  # noqa: E402
from load_matthew_full import infer_pos, parse_greekbible_chapter_html  # noqa: E402
from sync_client import ReaderStore, build_clauses_from_alignment  # noqa: E402

try:
    import pygame as _pygame  # noqa: F401
    from main import KoineReaderApp, run_selfcheck  # noqa: E402

    HAS_PYGAME = True
except ModuleNotFoundError:
    HAS_PYGAME = False


class TestMatthewFullGGSDAndNotes(unittest.TestCase):
    def test_parse_ggsd_runs_html_picks_complete_and_newest_driver(self) -> None:
        sample_html = """
        <table>
        <tr>
          <td><a class="verse-link" href="/runs/Matthew_1_1_20261128T113907Z">Matthew 1:1</a>
            <span class="badge">✓</span></td>
          <td class="muted">8</td><td class="muted">0</td><td class="muted">0.0.6</td><td class="muted">Nov 28 11:45</td>
        </tr>
        <tr>
          <td><a class="verse-link" href="/runs/Matthew_1_1_20261128T214829Z">Matthew 1:1</a>
            <span class="badge">✓</span></td>
          <td class="muted">8</td><td class="muted">0</td><td class="muted">0.0.7</td><td class="muted">Nov 28 21:50</td>
        </tr>
        <tr>
          <td><a class="verse-link" href="/runs/Matthew_1_11_20261210T155000Z">Matthew 1:11</a>
          </td>
          <td class="muted">19</td><td class="muted">1</td><td class="muted">0.0.7</td><td class="muted">Dec 10 15:55</td>
        </tr>
        </table>
        """
        parsed = parse_ggsd_runs_html(sample_html)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed["Matthew 1:1"]["driver_version"], "0.0.7")
        self.assertEqual(parsed["Matthew 1:1"]["is_complete"], 1)
        self.assertEqual(parsed["Matthew 1:1"]["run_slug"], "Matthew_1_1_20261128T214829Z")
        self.assertEqual(parsed["Matthew 1:11"]["is_complete"], 0)
        self.assertEqual(parse_verse_ref("Matthew 4:10"), ("Matthew", 4, 10))

    def test_build_clauses_from_alignment_splits_on_greek_cadence_marks(self) -> None:
        text = "Ὕπαγε, Σατανᾶ· γέγραπται."
        chars = list(text)
        starts = [round(i * 0.1, 3) for i in range(len(chars))]
        ends = [round((i + 1) * 0.1, 3) for i in range(len(chars))]
        clauses, words = build_clauses_from_alignment(text, chars, starts, ends)
        self.assertEqual([c["text"] for c in clauses], ["Ὕπαγε,", "Σατανᾶ·", "γέγραπται."])
        self.assertEqual([c["mark"] for c in clauses], [",", "·", "."])
        self.assertEqual(len(words), 3)
        self.assertLess(clauses[0]["start_s"], clauses[0]["end_s"])
        self.assertLess(clauses[1]["start_s"], clauses[1]["end_s"])

    def test_parse_greekbible_chapter_html_and_infer_pos(self) -> None:
        mock_html = """
        <script>
        const data = [{"type":"data","data":{passage:[{verseNumber:"1"},{word:"Βίβλος",parsing:"----nsf-",lemma:"βίβλος",root:"bi/blos"},{word:"λέγει.",parsing:"3pai-s--",lemma:"λέγω",root:"le/gw"}],chapterNum:1}}];
        </script>
        <span data-over-tt="a written book" class="word relative word-1">Βίβλος </span>
        <span data-over-tt="he says" class="word relative word-2">λέγει. </span>
        """
        verses = parse_greekbible_chapter_html(mock_html)
        self.assertEqual(len(verses), 1)
        vnum, toks = verses[0]
        self.assertEqual(vnum, "1")
        self.assertEqual(len(toks), 2)
        self.assertEqual(toks[0]["surface"], "Βίβλος")
        self.assertEqual(toks[0]["gloss_gb"], "a written book")
        self.assertEqual(infer_pos(toks[0]["parse"], toks[0]["lemma"]), "N-")
        self.assertEqual(infer_pos(toks[1]["parse"], toks[1]["lemma"]), "V-")

    def test_ggsd_zlib_roundtrip_notes_and_headless_ui_tabs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = ReaderStore(root)
            (store.notes_dir / "01_papyri_sample.md").write_text(
                "---\n"
                "title: Papyri Witness Sample\n"
                "scope: Matthew 4:10\n"
                "witnesses: P4, Sinaiticus, Vaticanus\n"
                "---\n"
                "# Notes on Matthew 4:10\nSample textual note body.\n",
                encoding="utf-8",
            )
            store.sync_notes_dir()
            matched = store.list_research_notes(verse_ref="Matthew 4:10")
            self.assertEqual(len(matched), 1)
            self.assertIn("Sinaiticus", matched[0]["witnesses"])

            # Populate 1 chapter + GGSD verse + alignment and verify all 3 modal tabs render cleanly
            (store.texts_dir / "04_matthew_04.json").write_text(
                '{"doc_id":"04_matthew_04","book_en":"Matthew","chapter":4,"title_en":"Matthew 4",'
                '"subtitle_en":"Wilderness","verses":[{"ref":"4:10","tokens":['
                '{"pos":"V-","parse":"2PAD-S--","surface":"Ὕπαγε,","word":"Ὕπαγε","norm":"ὕπαγε","lemma":"ὑπάγω","gloss_gb":"depart"},'
                '{"pos":"N-","parse":"----VSM-","surface":"Σατανᾶ·","word":"Σατανᾶ","norm":"Σατανᾶ","lemma":"Σατανᾶς","gloss_gb":"adversary"}'
                ']}]}',
                encoding="utf-8",
            )
            store.upsert_ggsd_verse(
                verse_ref="Matthew 4:10",
                run_slug="Matthew_4_10_20261129T081933Z",
                driver_version="0.0.7",
                status="complete",
                is_complete=1,
                word_count=2,
                gates_count=0,
                finished_label="Nov 29",
                decoding={
                    "verse_ref": "Matthew 4:10",
                    "driver_version": "0.0.7",
                    "words": [
                        {
                            "surface": "Ὕπαγε",
                            "description": "2nd sg imperative of ὑπάγω",
                            "cadence_role": {"role": "plain_term", "domain": 0, "status": "proposed"},
                            "reference_grade": {"grade": "R3_logeion_closed", "n_dictionaries": 9},
                            "possible_interpretations": ["depart", "bring under yoke"],
                        }
                    ],
                    "explicit_math_translation": ["cadence: [0]Ὕπαγε:comma [1]Σατανᾶ:ano_teleia"],
                    "gates": [],
                },
                report_md="# Matthew 4:10 Report\n",
            )
            store.upsert_logeion_lemma(
                {
                    "lemma": "ὑπάγω",
                    "url": "https://logeion.uchicago.edu/%E1%BD%91%CF%80%CE%AC%CE%B3%CF%89",
                    "shortdefs": ["ὑπάγω, to lead"],
                    "dictionaries": [{"dictionary": "LSJ", "lemma": "ὑπάγω", "text": "lead under; withdraw"}],
                }
            )
            v_wrap, w_dec = store.lookup_ggsd_word("Matthew 4:10", 0, "Ὕπαγε")
            self.assertIsNotNone(v_wrap)
            self.assertIsNotNone(w_dec)
            assert w_dec is not None
            self.assertEqual(w_dec["surface"], "Ὕπαγε")

            if HAS_PYGAME:
                for tab_idx in (0, 1, 2):
                    png = root / f"tab_{tab_idx}.png"
                    rc = run_selfcheck(png, store, "lexicon", cursor_idx=0, doc_id="04_matthew_04", tab=tab_idx)
                    self.assertEqual(rc, 0)
                    self.assertTrue(png.is_file() and png.stat().st_size > 2000)

                notes_png = root / "notes.png"
                self.assertEqual(run_selfcheck(notes_png, store, "notes"), 0)
                self.assertTrue(notes_png.is_file() and notes_png.stat().st_size > 2000)

                app = KoineReaderApp(store, initial_view="passages")
                self.assertEqual(app.active_full_verse_ref(), "Matthew 4:10")


if __name__ == "__main__":
    unittest.main()

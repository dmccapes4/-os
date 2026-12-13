"""Adelaine quick-command Script Deck bindings."""

from __future__ import annotations

from pathlib import Path
import shutil
import sys
import tempfile
import unittest

PAD_DIR = Path(__file__).resolve().parents[1] / "pad"
SCRIPTS_SRC = Path(__file__).resolve().parents[1] / "scripts"
if str(PAD_DIR) not in sys.path:
    sys.path.insert(0, str(PAD_DIR))

from script_makefile import discover_scripts, parse_makefile_bindings, sync_makefile  # noqa: E402


class TestAdelaineScripts(unittest.TestCase):
    def test_quick_command_face_bindings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdir = Path(tmp)
            for name in (
                "adelaine.sh",
                "adelaine_setup.sh",
                "adelaine_retrieve.sh",
                "adelaine_monitor.sh",
                "adelaine_recover.sh",
                "adelaine_radio.sh",
                "adelaine_ble_cmd.py",
                "hello_gadget.sh",
                "qwen_chat.py",
                "Makefile",
                ".adelaine_lib.sh",
            ):
                src = SCRIPTS_SRC / name
                if src.exists():
                    shutil.copy(src, sdir / name)

            entries = discover_scripts(sdir)
            targets = {t for t, _ in entries}
            for t in (
                "adelaine_setup",
                "adelaine_retrieve",
                "adelaine_monitor",
                "adelaine_recover",
                "adelaine_radio",
                "adelaine",
            ):
                self.assertIn(t, targets)
            self.assertNotIn("adelaine_lib", targets)

            _entries, bindings = sync_makefile(sdir)
            self.assertEqual(bindings["A"], "adelaine_setup")
            self.assertEqual(bindings["B"], "adelaine_retrieve")
            self.assertEqual(bindings["X"], "adelaine_monitor")
            self.assertEqual(bindings["Y"], "adelaine_recover")
            self.assertEqual(bindings.get("R", ""), "")

            shipped = parse_makefile_bindings((SCRIPTS_SRC / "Makefile").read_text(encoding="utf-8"))
            self.assertEqual(shipped["A"], "adelaine_setup")
            self.assertEqual(shipped["B"], "adelaine_retrieve")
            self.assertEqual(shipped["X"], "adelaine_monitor")
            self.assertEqual(shipped["Y"], "adelaine_recover")
            self.assertEqual(shipped.get("R", ""), "")

            help_txt = (SCRIPTS_SRC / "adelaine.sh").read_text(encoding="utf-8")
            for word in ("setup", "monitor", "retrieve", "recover", "radio", "Script Deck"):
                self.assertIn(word, help_txt)
            deck = (Path(__file__).resolve().parents[1] / "pad" / "script_deck.py").read_text(encoding="utf-8")
            self.assertIn("open_radio", deck)
            self.assertIn("Adelaine Radio", deck)


if __name__ == "__main__":
    unittest.main()

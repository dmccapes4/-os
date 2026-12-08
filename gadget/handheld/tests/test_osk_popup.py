"""Unit tests for the GPi Case 2W ddgr On-Screen Keyboard & Retro Thumbwheel popup."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

PAD_DIR = Path(__file__).resolve().parents[1] / "pad"
if str(PAD_DIR) not in sys.path:
    sys.path.insert(0, str(PAD_DIR))

from osk_popup import PopupState, load_history, save_history  # noqa: E402


class TestOskPopup(unittest.TestCase):
    def test_default_starts_on_home_row_f(self) -> None:
        st = PopupState()
        self.assertEqual(st.mode, "grid")
        self.assertEqual((st.row, st.col), (2, 3))
        st.activate_primary()
        self.assertEqual(st.text, "f")

    def test_grid_navigation_shift_and_actions(self) -> None:
        st = PopupState()
        # Move up to 'r' (row 1, col 3), type 'r'
        st.move_dpad(0, -1)
        st.activate_primary()
        self.assertEqual(st.text, "r")

        # Toggle shift, move left to 'E' (row 1, col 2), type 'E'
        st.shifted = True
        st.move_dpad(-1, 0)
        st.activate_primary()
        self.assertEqual(st.text, "rE")

        # Move down to action row (row 4, col 2 = SPACE), press A
        st.move_dpad(0, 3)
        self.assertEqual(st.row, 4)
        st.activate_primary()
        self.assertEqual(st.text, "rE ")

        # Move right on action row -> BKSP -> CLEAR -> GO
        st.move_dpad(1, 0)  # BKSP
        st.activate_primary()
        self.assertEqual(st.text, "rE")

        st.move_dpad(2, 0)  # GO / ENTER
        st.activate_primary()
        self.assertTrue(st.submitted)

    def test_wheel_mode_char_and_token_drums(self) -> None:
        st = PopupState(history=["john 1:1 morphgnt"])
        st.toggle_mode()
        self.assertEqual(st.mode, "wheel")
        # Default char_idx=1 -> 'a'
        st.activate_primary()
        self.assertEqual(st.text, "a")
        # Step +5 notches -> 'f'
        st.step_wheel(5)
        st.activate_primary()
        self.assertEqual(st.text, "af")

        # Switch to right drum (history + quick tokens)
        st.move_dpad(1, 0)
        self.assertEqual(st.drum, 1)
        st.clear()
        st.activate_primary()
        self.assertEqual(st.text, "john 1:1 morphgnt")

    def test_history_roundtrip_deduplicates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hp = Path(tmp) / "ddgr_history.json"
            save_history(hp, "koine greek")
            save_history(hp, "debian bookworm")
            save_history(hp, "koine greek")
            self.assertEqual(load_history(hp), ["koine greek", "debian bookworm"])


if __name__ == "__main__":
    unittest.main()

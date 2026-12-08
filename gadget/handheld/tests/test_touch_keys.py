"""Real hit regions and shared input behavior for Krotoa's touch adaptation."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pad"))
from osk_popup import PopupState
from touch_keys import buttons, tap


class TouchKeys(unittest.TestCase):
    def press(self, state, action, browser=False):
        b = next(b for b in buttons(state, browser) if b.action == action)
        x, y, w, h = b.rect
        return tap(state, x+w/2, y+h/2, browser)

    def test_type_edit_submit_same_shared_state(self):
        s = PopupState()
        self.press(s, "key:1:0")  # q
        self.press(s, "action:0")  # shift
        self.press(s, "key:2:0")  # A
        self.press(s, "action:1")  # space
        self.press(s, "action:2")  # backspace
        self.assertEqual(s.text, "qA")
        self.assertEqual(self.press(s, "action:4"), "submit")
        self.assertFalse(s.submitted)

    def test_gaps_and_empty_submission_do_nothing(self):
        s = PopupState()
        self.assertIsNone(tap(s, 75, 240))
        self.assertIsNone(self.press(s, "action:4"))
        self.assertEqual(s.text, "")

    def test_browser_and_search_controls_are_distinct(self):
        s = PopupState()
        self.assertEqual(self.press(s, "result:1"), "result:1")
        self.assertEqual(self.press(s, "bookmark", True), "bookmark")
        self.assertEqual(self.press(s, "bookmarks", True), "bookmarks")
        self.assertEqual(self.press(s, "tab", True), "tab")
        self.assertFalse(any(b.action.startswith("result:") for b in buttons(s, True)))

    def test_wheel_reuses_history_and_char_model(self):
        s = PopupState(history=["koine greek"])
        self.press(s, "mode")
        self.assertEqual(s.mode, "wheel")
        self.press(s, "wheel:1:0")
        self.assertEqual(s.text, "koine greek")
        self.press(s, "action:3")
        self.press(s, "wheel:0:0")
        self.assertEqual(s.text, "a")


if __name__ == "__main__":
    unittest.main()

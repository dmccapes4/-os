"""Terminal editing must cover shell syntax without buffering typed secrets."""
from pathlib import Path
import string
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pad'))
from terminal_keys import TerminalKeys, buttons, view_buttons


class TerminalInput(unittest.TestCase):
    def test_all_printable_ascii_is_available(self):
        available = set()
        for shifted, symbols in ((False, False), (True, False), (False, True)):
            available.update(b.action[5:] for b in buttons(TerminalKeys(shifted=shifted, symbols=symbols))
                             if b.action.startswith('char:'))
        self.assertEqual(available, set(string.ascii_letters + string.digits + string.punctuation + ' '))

    def test_modifiers_apply_once_and_characters_are_not_stored(self):
        state = TerminalKeys()
        self.assertIsNone(state.press('ctrl'))
        stroke = state.press('char:o')
        self.assertTrue(stroke.ctrl)
        self.assertFalse(state.press('char:a').ctrl)
        state.press('alt')
        self.assertTrue(state.press('char:b').alt)
        self.assertFalse(state.alt)
        self.assertFalse(hasattr(state, 'text'))
        self.assertFalse(hasattr(state, 'history'))

    def test_nano_save_exit_and_shift_selection(self):
        state = TerminalKeys()
        self.assertTrue(state.press('ctrlkey:o').ctrl)
        self.assertTrue(state.press('ctrlkey:x').ctrl)
        state.press('shift')
        self.assertTrue(state.press('special:Right').shift)
        self.assertEqual(state.press('special:Return').value, 'Return')

    def test_buttons_are_reachable_and_do_not_overlap(self):
        for state in (TerminalKeys(), TerminalKeys(symbols=True)):
            all_buttons = buttons(state) + view_buttons()
            for i, button in enumerate(all_buttons):
                x, y, w, h = button.rect
                self.assertTrue(0 <= x < x+w <= 720 and 0 <= y < y+h <= 680)
                self.assertEqual([b for b in all_buttons if b.contains(x+w/2, y+h/2)], [button])
                for other in all_buttons[i+1:]:
                    a, b, c, d = other.rect
                    self.assertFalse(x < a+c and a < x+w and y < b+d and b < y+h)


if __name__ == '__main__':
    unittest.main()

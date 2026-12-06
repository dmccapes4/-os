"""UTF-8 multi-line text buffer with undo and reversible Smart Sigma (σ <-> ς)."""

from __future__ import annotations

from pathlib import Path
from state_machine import GREEK_LETTER_CHARS, WORD_BOUNDARY_CHARS


class TextBuffer:
    def __init__(self, filepath: Path | None = None) -> None:
        self.filepath: Path | None = filepath
        self.lines: list[str] = [""]
        self.row: int = 0
        self.col: int = 0
        self.scroll_row: int = 0
        self.modified: bool = False
        self._undo_stack: list[tuple[list[str], int, int]] = []

        if filepath is not None and filepath.exists():
            self.load(filepath)

    def _push_undo(self) -> None:
        snap = (list(self.lines), self.row, self.col)
        if not self._undo_stack or self._undo_stack[-1][0] != snap[0]:
            self._undo_stack.append(snap)
            if len(self._undo_stack) > 200:
                self._undo_stack.pop(0)

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        lines, row, col = self._undo_stack.pop()
        self.lines = lines
        self.row = min(row, len(self.lines) - 1)
        self.col = min(col, len(self.lines[self.row]))
        self.modified = True
        return True

    def new_document(self) -> None:
        self._push_undo()
        self.lines = [""]
        self.row = 0
        self.col = 0
        self.scroll_row = 0
        self.modified = False

    def load(self, path: Path) -> None:
        raw = path.read_text(encoding="utf-8")
        split = raw.split("\n")
        self.lines = split if split else [""]
        self.filepath = path
        self.row = len(self.lines) - 1
        self.col = len(self.lines[self.row])
        self.scroll_row = 0
        self.modified = False
        self._undo_stack.clear()

    def save(self, path: Path | None = None) -> Path:
        target = path or self.filepath
        if target is None:
            target = Path(__file__).resolve().parent.parent / "notes" / "scratch.gk"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.full_text(), encoding="utf-8")
        self.filepath = target
        self.modified = False
        return target

    def full_text(self) -> str:
        return "\n".join(self.lines)

    def line_prefix_before_caret(self) -> str:
        return self.lines[self.row][: self.col]

    def apply_smart_sigma_before_char(self, next_ch: str, enabled: bool) -> None:
        """Re-open trailing final ς -> σ if another Greek letter continues the word;
        close trailing medial σ -> ς if a word boundary follows.
        """
        if not enabled or self.col == 0:
            return
        line = self.lines[self.row]
        prev = line[self.col - 1]
        if prev == "ς" and next_ch in GREEK_LETTER_CHARS:
            self._push_undo()
            self.lines[self.row] = line[: self.col - 1] + "σ" + line[self.col :]
            self.modified = True
        elif prev == "σ" and (next_ch in WORD_BOUNDARY_CHARS or next_ch not in GREEK_LETTER_CHARS):
            after_ok = self.col >= len(line) or line[self.col] not in GREEK_LETTER_CHARS
            if after_ok:
                self._push_undo()
                self.lines[self.row] = line[: self.col - 1] + "ς" + line[self.col :]
                self.modified = True

    def finalize_sigma_at_caret(self, enabled: bool) -> None:
        """Close medial σ -> ς when leaving a word via Enter or navigation."""
        if not enabled or self.col == 0:
            return
        line = self.lines[self.row]
        if line[self.col - 1] == "σ":
            after_ok = self.col >= len(line) or line[self.col] not in GREEK_LETTER_CHARS
            if after_ok:
                self._push_undo()
                self.lines[self.row] = line[: self.col - 1] + "ς" + line[self.col :]
                self.modified = True

    def insert_text(self, text: str, smart_sigma: bool = True) -> None:
        if not text:
            return
        self._push_undo()
        for ch in text:
            if ch == "\r":
                continue
            if ch == "\n":
                self.finalize_sigma_at_caret(smart_sigma)
                line = self.lines[self.row]
                before, after = line[: self.col], line[self.col :]
                self.lines[self.row] = before
                self.row += 1
                self.lines.insert(self.row, after)
                self.col = 0
            else:
                self.apply_smart_sigma_before_char(ch, smart_sigma)
                line = self.lines[self.row]
                self.lines[self.row] = line[: self.col] + ch + line[self.col :]
                self.col += len(ch)
        self.modified = True

    def backspace(self) -> None:
        if self.col > 0:
            self._push_undo()
            line = self.lines[self.row]
            self.lines[self.row] = line[: self.col - 1] + line[self.col :]
            self.col -= 1
            self.modified = True
        elif self.row > 0:
            self._push_undo()
            prev_len = len(self.lines[self.row - 1])
            self.lines[self.row - 1] += self.lines[self.row]
            self.lines.pop(self.row)
            self.row -= 1
            self.col = prev_len
            self.modified = True

    def delete_forward(self) -> None:
        line = self.lines[self.row]
        if self.col < len(line):
            self._push_undo()
            self.lines[self.row] = line[: self.col] + line[self.col + 1 :]
            self.modified = True
        elif self.row + 1 < len(self.lines):
            self._push_undo()
            self.lines[self.row] += self.lines.pop(self.row + 1)
            self.modified = True

    def move_left(self, smart_sigma: bool = True) -> None:
        self.finalize_sigma_at_caret(smart_sigma)
        if self.col > 0:
            self.col -= 1
        elif self.row > 0:
            self.row -= 1
            self.col = len(self.lines[self.row])

    def move_right(self, smart_sigma: bool = True) -> None:
        self.finalize_sigma_at_caret(smart_sigma)
        if self.col < len(self.lines[self.row]):
            self.col += 1
        elif self.row + 1 < len(self.lines):
            self.row += 1
            self.col = 0

    def move_up(self, smart_sigma: bool = True) -> None:
        self.finalize_sigma_at_caret(smart_sigma)
        if self.row > 0:
            self.row -= 1
            self.col = min(self.col, len(self.lines[self.row]))

    def move_down(self, smart_sigma: bool = True) -> None:
        self.finalize_sigma_at_caret(smart_sigma)
        if self.row + 1 < len(self.lines):
            self.row += 1
            self.col = min(self.col, len(self.lines[self.row]))

    def move_home(self, smart_sigma: bool = True) -> None:
        self.finalize_sigma_at_caret(smart_sigma)
        self.col = 0

    def move_end(self, smart_sigma: bool = True) -> None:
        self.finalize_sigma_at_caret(smart_sigma)
        self.col = len(self.lines[self.row])

    def ensure_caret_visible(self, visible_rows: int) -> None:
        visible_rows = max(1, visible_rows)
        if self.row < self.scroll_row:
            self.scroll_row = self.row
        elif self.row >= self.scroll_row + visible_rows:
            self.scroll_row = self.row - visible_rows + 1

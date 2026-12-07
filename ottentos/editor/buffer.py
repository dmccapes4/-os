"""UTF-8 multi-line text buffer with:
- Reversible Smart Sigma (σ <-> ς)
- Dual arrow-key cursor navigation (`char` mode vs `word` mode)
- Strict no-implicit-wrap on Left/Right (explicit double-tap at line edge required to wrap)
- Closest-word business logic for Up/Down in `word` mode
- Three clipboard selection workflows: Copy Entire Text, Copy Section (Start->End word), Pick Word Series + Enter
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import time
import unicodedata

from state_machine import GREEK_LETTER_CHARS, WORD_BOUNDARY_CHARS

DOUBLE_TAP_WRAP_MS = 550
APOSTROPHE_CHARS = frozenset({"'", "ʼ", "’", "᾽"})


def _default_now_ms() -> int:
    return int(time.monotonic() * 1000)


def is_word_char(ch: str) -> bool:
    if not ch:
        return False
    if ch in GREEK_LETTER_CHARS or ch.isalnum():
        return True
    # Include Unicode combining marks (Mn/Mc/Me) so NFD accented words never split into single chars
    return unicodedata.category(ch).startswith("M")


@dataclass(frozen=True)
class WordSpan:
    row: int
    start_col: int
    end_col: int
    text: str

    @property
    def mid_col(self) -> float:
        return (self.start_col + self.end_col) / 2.0


class TextBuffer:
    def __init__(self, filepath: Path | None = None) -> None:
        self.filepath: Path | None = filepath
        self.lines: list[str] = [""]
        self.row: int = 0
        self.col: int = 0
        self.scroll_row: int = 0
        self.modified: bool = False
        self._undo_stack: list[tuple[list[str], int, int]] = []

        # Cursor browse mode: "char" or "word"
        self.nav_mode: str = "char"
        # Edge-wrap latch: (direction "left"|"right", row, col, timestamp_ms)
        self._edge_latch: tuple[str, int, int, int] | None = None

        # Interactive clipboard copy modes: None | "section" | "series"
        self.copy_mode: str | None = None
        self._nav_mode_before_copy: str | None = None
        self.section_start: WordSpan | None = None
        self.last_section_range: tuple[tuple[int, int], tuple[int, int]] | None = None
        self.picked_words: list[WordSpan] = []

        if filepath is not None and filepath.exists():
            self.load(filepath)

    def _clear_edge_latch(self) -> None:
        self._edge_latch = None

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
        self._clear_edge_latch()
        return True

    def new_document(self) -> None:
        self._push_undo()
        self.lines = [""]
        self.row = 0
        self.col = 0
        self.scroll_row = 0
        self.modified = False
        self._clear_edge_latch()
        self.cancel_copy_mode()

    def load(self, path: Path) -> None:
        raw = unicodedata.normalize("NFC", path.read_text(encoding="utf-8"))
        split = raw.split("\n")
        self.lines = split if split else [""]
        self.filepath = path
        self.row = len(self.lines) - 1
        self.col = len(self.lines[self.row])
        self.scroll_row = 0
        self.modified = False
        self._undo_stack.clear()
        self._clear_edge_latch()
        self.cancel_copy_mode()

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

    # ── Word Tokenization & Cursor Selection ──────────────────────────────────

    def words_on_line(self, row: int) -> list[WordSpan]:
        if row < 0 or row >= len(self.lines):
            return []
        line = self.lines[row]
        n = len(line)
        spans: list[WordSpan] = []
        i = 0
        while i < n:
            if not is_word_char(line[i]):
                i += 1
                continue
            start = i
            i += 1
            while i < n:
                if is_word_char(line[i]):
                    i += 1
                elif line[i] in APOSTROPHE_CHARS and (i + 1 < n and is_word_char(line[i + 1])):
                    # Keep internal/elided apostrophe inside token if letters continue, or trailing elision like δι'
                    i += 1
                elif line[i] in APOSTROPHE_CHARS and i > start and is_word_char(line[i - 1]):
                    i += 1
                    break
                else:
                    break
            spans.append(WordSpan(row=row, start_col=start, end_col=i, text=line[start:i]))
        return spans

    def word_at(self, row: int, col: int, snap_nearest: bool = False) -> WordSpan | None:
        spans = self.words_on_line(row)
        if not spans:
            return None
        for w in spans:
            if w.start_col <= col < w.end_col:
                return w
        # Check right-edge touch (e.g., caret right at end of word)
        for w in spans:
            if col == w.end_col:
                return w
        if not snap_nearest:
            return None
        return min(
            spans,
            key=lambda w: min(abs(col - w.start_col), abs(col - w.end_col - 0.01), abs(col - w.mid_col)),
        )

    def set_nav_mode(self, mode: str) -> None:
        assert mode in ("char", "word")
        self.nav_mode = mode
        self._clear_edge_latch()
        if mode == "word":
            w = self.word_at(self.row, self.col, snap_nearest=True)
            if w is not None:
                self.col = w.start_col

    def toggle_nav_mode(self) -> str:
        self.set_nav_mode("word" if self.nav_mode == "char" else "char")
        return self.nav_mode

    def selected_unit(self) -> tuple[str, str, WordSpan | tuple[int, int, int] | None]:
        """Return `(unit_kind, text, span_info)` for the active cursor in `char` or `word` mode.
        When `copy_mode` is `'section'` or `'series'`, selection is strictly word-granular.
        """
        if self.nav_mode == "word" or self.copy_mode in ("section", "series"):
            w = self.word_at(self.row, self.col, snap_nearest=True)
            if w is not None:
                return ("word", w.text, w)
            return ("word", "", None)

        line = self.lines[self.row]
        if not line:
            return ("char", "", None)
        idx = self.col if self.col < len(line) else len(line) - 1
        ch = line[idx]
        # If caret is sitting on a space right after a typed character, fall back to preceding char when speaking
        if ch.isspace() and self.col > 0 and not line[self.col - 1].isspace():
            idx = self.col - 1
            ch = line[idx]
        if ch.isspace():
            return ("char", "", (self.row, idx, idx + 1))
        return ("char", ch, (self.row, idx, idx + 1))

    # ── Smart Sigma & Text Editing ────────────────────────────────────────────

    def apply_smart_sigma_before_char(self, next_ch: str, enabled: bool) -> None:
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
        if not enabled or self.col == 0:
            return
        line = self.lines[self.row]
        if line[self.col - 1] == "σ":
            after_ok = self.col >= len(line) or line[self.col] not in GREEK_LETTER_CHARS
            if after_ok:
                self._push_undo()
                self.lines[self.row] = line[: self.col - 1] + "ς" + line[self.col :]
                self.modified = True

    def insert_text(self, text: str, smart_sigma: bool = True) -> list[str]:
        """Insert `text` at caret (normalized to NFC) and return any words just completed."""
        if not text:
            return []
        text = unicodedata.normalize("NFC", text)
        self._clear_edge_latch()
        self._push_undo()
        completed_words: list[str] = []

        for ch in text:
            if ch == "\r":
                continue
            was_after_word_char = self.col > 0 and is_word_char(self.lines[self.row][self.col - 1])
            if ch == "\n":
                self.finalize_sigma_at_caret(smart_sigma)
                if was_after_word_char:
                    w = self.word_at(self.row, self.col, snap_nearest=False)
                    if w is not None and any(c in GREEK_LETTER_CHARS for c in w.text):
                        completed_words.append(w.text)
                line = self.lines[self.row]
                before, after = line[: self.col], line[self.col :]
                self.lines[self.row] = before
                self.row += 1
                self.lines.insert(self.row, after)
                self.col = 0
            else:
                self.apply_smart_sigma_before_char(ch, smart_sigma)
                if was_after_word_char and not is_word_char(ch) and ch not in APOSTROPHE_CHARS:
                    w = self.word_at(self.row, self.col, snap_nearest=False)
                    if w is not None and any(c in GREEK_LETTER_CHARS for c in w.text):
                        completed_words.append(w.text)
                line = self.lines[self.row]
                self.lines[self.row] = line[: self.col] + ch + line[self.col :]
                self.col += len(ch)
        self.modified = True
        return completed_words

    def backspace(self) -> None:
        self._clear_edge_latch()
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
        self._clear_edge_latch()
        line = self.lines[self.row]
        if self.col < len(line):
            self._push_undo()
            self.lines[self.row] = line[: self.col] + line[self.col + 1 :]
            self.modified = True
        elif self.row + 1 < len(self.lines):
            self._push_undo()
            self.lines[self.row] += self.lines.pop(self.row + 1)
            self.modified = True

    # ── Arrow-Key Cursor Navigation (Strict Explicit Edge Wrap) ───────────────

    def _check_or_arm_edge_wrap(self, direction: str, now_ms: int) -> bool:
        """Return True only if an explicit second press occurred at this exact line edge within window."""
        if self._edge_latch is not None:
            ldir, lrow, lcol, lts = self._edge_latch
            if ldir == direction and lrow == self.row and lcol == self.col and 0 <= (now_ms - lts) <= DOUBLE_TAP_WRAP_MS:
                self._edge_latch = None
                return True
        self._edge_latch = (direction, self.row, self.col, now_ms)
        return False

    def move_left(self, smart_sigma: bool = True, now_ms: int | None = None) -> str:
        ts = _default_now_ms() if now_ms is None else now_ms
        self.finalize_sigma_at_caret(smart_sigma)

        if self.nav_mode == "word":
            spans = self.words_on_line(self.row)
            if spans:
                cur = self.word_at(self.row, self.col, snap_nearest=True)
                idx = spans.index(cur) if cur in spans else 0
                if idx > 0:
                    self.col = spans[idx - 1].start_col
                    self._clear_edge_latch()
                    return ""
                # Already on first word of line -> clamp to its start and require double-tap to wrap
                self.col = spans[0].start_col
            else:
                self.col = 0

            if self.row == 0:
                self._clear_edge_latch()
                return "At first word of document"
            if self._check_or_arm_edge_wrap("left", ts):
                self.row -= 1
                prev_spans = self.words_on_line(self.row)
                self.col = prev_spans[-1].start_col if prev_spans else 0
                return "Wrapped ← to previous line"
            return "Left line edge — double-tap Left to wrap ↑"

        # CHAR mode
        if self.col > 0:
            self.col -= 1
            self._clear_edge_latch()
            return ""
        if self.row == 0:
            self._clear_edge_latch()
            return "At start of document"
        if self._check_or_arm_edge_wrap("left", ts):
            self.row -= 1
            prev_len = len(self.lines[self.row])
            self.col = max(0, prev_len - 1)
            return "Wrapped ← to previous line"
        return "Left line edge — double-tap Left to wrap ↑"

    def move_right(self, smart_sigma: bool = True, now_ms: int | None = None) -> str:
        ts = _default_now_ms() if now_ms is None else now_ms
        self.finalize_sigma_at_caret(smart_sigma)

        if self.nav_mode == "word":
            spans = self.words_on_line(self.row)
            if spans:
                cur = self.word_at(self.row, self.col, snap_nearest=True)
                idx = spans.index(cur) if cur in spans else len(spans) - 1
                if idx + 1 < len(spans):
                    self.col = spans[idx + 1].start_col
                    self._clear_edge_latch()
                    return ""
                self.col = spans[-1].start_col
            else:
                self.col = len(self.lines[self.row])

            if self.row + 1 >= len(self.lines):
                self._clear_edge_latch()
                return "At last word of document"
            if self._check_or_arm_edge_wrap("right", ts):
                self.row += 1
                next_spans = self.words_on_line(self.row)
                self.col = next_spans[0].start_col if next_spans else 0
                return "Wrapped → to next line"
            return "Right line edge — double-tap Right to wrap ↓"

        # CHAR mode
        line_len = len(self.lines[self.row])
        if self.col < line_len:
            self.col += 1
            self._clear_edge_latch()
            return ""
        if self.row + 1 >= len(self.lines):
            self._clear_edge_latch()
            return "At end of document"
        if self._check_or_arm_edge_wrap("right", ts):
            self.row += 1
            self.col = 0
            return "Wrapped → to next line"
        return "Right line edge — double-tap Right to wrap ↓"

    @staticmethod
    def _pick_closest_word_on_line(
        candidates: list[WordSpan], anchor_start: int, anchor_end: int, anchor_mid: float
    ) -> WordSpan:
        def _score(w: WordSpan) -> tuple[float, float, int]:
            overlap = min(w.end_col, anchor_end) - max(w.start_col, anchor_start)
            if overlap > 0:
                # Overlapping horizontal span wins first; larger overlap & closer midpoint break ties
                return (-float(overlap), abs(w.mid_col - anchor_mid), w.start_col)
            if anchor_mid < w.start_col:
                gap = w.start_col - anchor_mid
            elif anchor_mid > w.end_col:
                gap = anchor_mid - w.end_col
            else:
                gap = 0.0
            return (gap, abs(w.mid_col - anchor_mid), w.start_col)

        return min(candidates, key=_score)

    def move_up(self, smart_sigma: bool = True) -> str:
        self._clear_edge_latch()
        self.finalize_sigma_at_caret(smart_sigma)
        if self.row == 0:
            return ""

        if self.nav_mode == "word":
            cur = self.word_at(self.row, self.col, snap_nearest=True)
            a_start = cur.start_col if cur else self.col
            a_end = cur.end_col if cur else self.col + 1
            a_mid = cur.mid_col if cur else float(self.col)

            for r in range(self.row - 1, -1, -1):
                cands = self.words_on_line(r)
                if cands:
                    best = self._pick_closest_word_on_line(cands, a_start, a_end, a_mid)
                    self.row = best.row
                    self.col = best.start_col
                    return ""
            self.row -= 1
            self.col = min(self.col, len(self.lines[self.row]))
            return ""

        self.row -= 1
        self.col = min(self.col, len(self.lines[self.row]))
        return ""

    def move_down(self, smart_sigma: bool = True) -> str:
        self._clear_edge_latch()
        self.finalize_sigma_at_caret(smart_sigma)
        if self.row + 1 >= len(self.lines):
            return ""

        if self.nav_mode == "word":
            cur = self.word_at(self.row, self.col, snap_nearest=True)
            a_start = cur.start_col if cur else self.col
            a_end = cur.end_col if cur else self.col + 1
            a_mid = cur.mid_col if cur else float(self.col)

            for r in range(self.row + 1, len(self.lines)):
                cands = self.words_on_line(r)
                if cands:
                    best = self._pick_closest_word_on_line(cands, a_start, a_end, a_mid)
                    self.row = best.row
                    self.col = best.start_col
                    return ""
            self.row += 1
            self.col = min(self.col, len(self.lines[self.row]))
            return ""

        self.row += 1
        self.col = min(self.col, len(self.lines[self.row]))
        return ""

    def move_home(self, smart_sigma: bool = True) -> None:
        self._clear_edge_latch()
        self.finalize_sigma_at_caret(smart_sigma)
        if self.nav_mode == "word":
            spans = self.words_on_line(self.row)
            self.col = spans[0].start_col if spans else 0
        else:
            self.col = 0

    def move_end(self, smart_sigma: bool = True) -> None:
        self._clear_edge_latch()
        self.finalize_sigma_at_caret(smart_sigma)
        if self.nav_mode == "word":
            spans = self.words_on_line(self.row)
            self.col = spans[-1].start_col if spans else len(self.lines[self.row])
        else:
            self.col = len(self.lines[self.row])

    # ── Three Clipboard Copy Workflows ────────────────────────────────────────

    def _enter_word_copy_mode(self, mode: str) -> None:
        if self.copy_mode is None:
            self._nav_mode_before_copy = self.nav_mode
        self.copy_mode = mode
        self.set_nav_mode("word")
        self.section_start = None
        self.last_section_range = None
        self.picked_words.clear()

    def _restore_nav_after_copy(self) -> None:
        if self._nav_mode_before_copy in ("char", "word"):
            prev = self._nav_mode_before_copy
            self._nav_mode_before_copy = None
            self.set_nav_mode(prev)

    def start_section_copy(self) -> None:
        self._enter_word_copy_mode("section")

    def start_series_copy(self) -> None:
        self._enter_word_copy_mode("series")

    def cancel_copy_mode(self) -> None:
        self.copy_mode = None
        self.section_start = None
        self.last_section_range = None
        self.picked_words.clear()
        self._restore_nav_after_copy()

    def extract_text_between(self, pos_a: tuple[int, int], pos_b: tuple[int, int]) -> str:
        (r1, c1), (r2, c2) = (pos_a, pos_b) if pos_a <= pos_b else (pos_b, pos_a)
        if r1 == r2:
            return self.lines[r1][c1:c2]
        chunks = [self.lines[r1][c1:]]
        for r in range(r1 + 1, r2):
            chunks.append(self.lines[r])
        chunks.append(self.lines[r2][:c2])
        return "\n".join(chunks)

    def handle_word_click_for_copy(self, row: int, col: int) -> tuple[str, str]:
        """Process a word click (or Space on cursor word) when `copy_mode` is `'section'` or `'series'`."""
        w = self.word_at(row, col, snap_nearest=True)
        if w is None:
            return ("no_word", "Click directly on a word")

        self.row = w.row
        self.col = w.start_col

        if self.copy_mode == "section":
            if self.section_start is None:
                self.section_start = w
                return ("section_start", f"Section START = «{w.text}» — now click END word")
            first, second = (
                (self.section_start, w)
                if (self.section_start.row, self.section_start.start_col) <= (w.row, w.start_col)
                else (w, self.section_start)
            )
            start_pos = (first.row, first.start_col)
            end_pos = (second.row, second.end_col)
            extracted = self.extract_text_between(start_pos, end_pos)
            self.last_section_range = (start_pos, end_pos)
            self.copy_mode = None
            self.section_start = None
            self._restore_nav_after_copy()
            return ("section_copied", extracted)

        if self.copy_mode == "series":
            if w in self.picked_words:
                self.picked_words.remove(w)
            else:
                self.picked_words.append(w)
            preview = " ".join(p.text for p in self.picked_words[-5:])
            return (
                "series_picked",
                f"Picked {len(self.picked_words)} word(s) [{preview}] — press Enter to copy",
            )

        return ("idle", "")

    def finish_series_copy(self) -> str | None:
        if self.copy_mode != "series":
            return None
        if not self.picked_words:
            self.cancel_copy_mode()
            return ""
        joined = " ".join(w.text for w in self.picked_words)
        self.cancel_copy_mode()
        return joined

    def ensure_caret_visible(self, visible_rows: int) -> None:
        visible_rows = max(1, visible_rows)
        if self.row < self.scroll_row:
            self.scroll_row = self.row
        elif self.row >= self.scroll_row + visible_rows:
            self.scroll_row = self.row - visible_rows + 1

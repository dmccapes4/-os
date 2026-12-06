"""Ottentos state machine implementing Fluent and Preview+Combinatorial modes."""

from __future__ import annotations

from dataclasses import dataclass, field
from validator import DIPHTHONG_FIRST_BASES, MatrixValidator, RuleRecord

# Word-boundary characters that convert trailing medial σ -> final ς
WORD_BOUNDARY_CHARS = frozenset(
    {" ", "\t", "\n", ",", ".", ";", ":", "·", "!", "?", ")", "]", "}", "»", '"', "'", "—", "-"}
)

GREEK_LETTER_CHARS = frozenset(
    "αβγδεζηθικλμνξοπρσςτυφχψω"
    "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ"
    + "".join(chr(cp) for cp in range(0x1F00, 0x2000))
    + "άέήίόύώϊϋΐΰΆΈΉΊΌΎΏΪΫ"
)

# Map keypad tokens to semantic (axis, value) operations
FLUENT_MARK_TOKENS: dict[str, tuple[str, str | bool]] = {
    "KP_4": ("cadence", "grave"),
    "KP_8": ("cadence", "circumflex"),
    "KP_6": ("cadence", "acute"),
    "KP_Divide": ("onset", "smooth"),
    "KP_Multiply": ("onset", "rough"),
    "KP_5": ("onset", "diaeresis"),
    "KP_2": ("iota_sub", True),
}

PREVIEW_MARK_TOKENS: dict[str, tuple[str, str | bool]] = {
    "KP_Left": ("cadence", "grave"),
    "KP_Up": ("cadence", "circumflex"),
    "KP_Right": ("cadence", "acute"),
    "KP_Down": ("iota_sub", True),
    "KP_Begin": ("onset", "diaeresis"),
    "KP_Divide": ("onset", "smooth"),
    "KP_Multiply": ("onset", "rough"),
}


def infer_word_position(preceding_line_prefix: str, base: str) -> str:
    """Determine 'initial', 'diphthong_second', 'medial_rho', or 'medial' from text before base."""
    if not preceding_line_prefix:
        return "initial"
    prev_char = preceding_line_prefix[-1]
    if prev_char in WORD_BOUNDARY_CHARS or prev_char not in GREEK_LETTER_CHARS:
        return "initial"
    if base in ("ρ", "Ρ") and prev_char in ("ρ", "ῤ", "Ρ"):
        return "medial_rho"
    # Check if prev_char is a word-initial bare diphthong first vowel (αυ, ευ, ηυ, ου)
    if base in ("υ", "ι", "Υ", "Ι") and prev_char in DIPHTHONG_FIRST_BASES:
        before_prev = preceding_line_prefix[:-1]
        if not before_prev or before_prev[-1] in WORD_BOUNDARY_CHARS or before_prev[-1] not in GREEK_LETTER_CHARS:
            return "diphthong_second"
    return "medial"


@dataclass
class ActiveNucleus:
    base: str
    word_position: str
    committed_layers: list[tuple[str, str | bool]] = field(default_factory=list)
    working_layer: tuple[str, str | bool] | None = None
    preview_override: RuleRecord | None = None
    combinatorial: bool = False
    branch_frozen: bool = False
    frozen_ring: list[RuleRecord] = field(default_factory=list)

    def effective_axes(
        self, extra: tuple[str, str | bool] | None = None
    ) -> tuple[str, str, bool] | None:
        """Fold committed_layers + working_layer (+ optional extra) into (onset, cadence, iota_sub).
        Returns None if two conflicting values land on the same axis (e.g. smooth ^ diaeresis).
        """
        onset = "none"
        cadence = "none"
        iota_sub = False
        layers = list(self.committed_layers)
        if self.working_layer is not None:
            layers.append(self.working_layer)
        if extra is not None:
            layers.append(extra)

        for axis, val in layers:
            if axis == "onset":
                assert isinstance(val, str)
                if onset != "none" and onset != val:
                    return None
                onset = val
            elif axis == "cadence":
                assert isinstance(val, str)
                if cadence != "none" and cadence != val:
                    return None
                cadence = val
            elif axis == "iota_sub":
                if iota_sub and val is True:
                    # Already true — idempotent no-op rather than crash, handled by caller
                    return None
                iota_sub = bool(val)
        return (onset, cadence, iota_sub)


class OttentosStateMachine:
    """Drives vowel composition according to BREATH_CADENCE_MATRIX.md."""

    def __init__(self, validator: MatrixValidator) -> None:
        self.validator = validator
        self.compose_armed: bool = True
        self.preview_mode: bool = False  # Synced with !numlock_on when composing
        self.smart_sigma: bool = True
        self.active: ActiveNucleus | None = None
        self.last_status_note: str = "Ready"

    def sync_numlock(self, numlock_on: bool) -> None:
        """Sync preview_mode from hardware NUM_LOCK state (NUM_LOCK OFF -> PREVIEW=True)."""
        self.preview_mode = not numlock_on

    def handle_multi_key(self) -> None:
        """MULTI_KEY arms compose (or toggles if no active vowel)."""
        if self.active is not None:
            self.compose_armed = True
        else:
            self.compose_armed = not self.compose_armed
        self.last_status_note = "Compose ARMED" if self.compose_armed else "Compose IDLE"

    def begin_nucleus(self, base: str, preceding_line_prefix: str, numlock_on: bool) -> bool:
        """Start composing a vowel or rho. Caller commits any prior active nucleus first."""
        if not self.compose_armed or not self.validator.is_composable_base(base):
            return False
        pos = infer_word_position(preceding_line_prefix, base)
        self.preview_mode = not numlock_on
        self.active = ActiveNucleus(base=base, word_position=pos)
        self.last_status_note = f"Composing {base} ({pos})"
        return True

    def current_record(self) -> RuleRecord | None:
        if self.active is None:
            return None
        if self.active.preview_override is not None:
            return self.active.preview_override
        axes = self.active.effective_axes()
        if axes is None:
            return self.validator.bare_record(self.active.base)
        onset, cadence, iota_sub = axes
        return self.validator.resolve(
            self.active.base, onset, cadence, iota_sub, self.active.word_position
        ) or self.validator.bare_record(self.active.base)

    def current_glyph(self) -> str:
        rec = self.current_record()
        if rec is not None:
            return rec.glyph
        return self.active.base if self.active is not None else ""

    def commit_and_clear(self) -> str | None:
        """Finalize active nucleus and return its UTF-8 glyph (or None if nothing active)."""
        if self.active is None:
            return None
        glyph = self.current_glyph()
        self.active = None
        self.last_status_note = f"Committed {glyph}"
        return glyph

    def current_preview_ring(self) -> list[RuleRecord]:
        """Compute legal preview candidates for the active nucleus."""
        if self.active is None:
            return []
        if self.active.branch_frozen and self.active.frozen_ring:
            return list(self.active.frozen_ring)

        # Extract already-committed constraints (from KP_Insert / KP_Add)
        fixed_onset: str | None = None
        fixed_cadence: str | None = None
        fixed_iota: bool | None = None
        for axis, val in self.active.committed_layers:
            if axis == "onset":
                fixed_onset = str(val)
            elif axis == "cadence":
                fixed_cadence = str(val)
            elif axis == "iota_sub":
                fixed_iota = bool(val)

        # If not yet in combinatorial mode and working_layer picked Series 1 or Series 2:
        series_filter: str | None = None
        if not self.active.combinatorial and not self.active.committed_layers and self.active.working_layer:
            w_axis, _ = self.active.working_layer
            if w_axis == "cadence":
                series_filter = "series1_medial"
                fixed_iota = False
            elif w_axis == "onset":
                series_filter = "series2_onset"
                fixed_iota = False

        return self.validator.legal_preview_ring(
            base=self.active.base,
            word_position=self.active.word_position,
            fixed_onset=fixed_onset,
            fixed_cadence=fixed_cadence,
            fixed_iota=fixed_iota,
            series_filter=series_filter,
        )

    def handle_keypad_token(self, token: str, numlock_on: bool) -> tuple[str, str | None]:
        """Process a resolved keypad token.
        Returns (action, payload):
          - ("noop", None): ignored or illegal mark (strict no-op, state unchanged)
          - ("updated", None): active cell updated in place
          - ("commit", glyph): KP_Enter pressed -> commit glyph into buffer
          - ("passthrough_enter", None): KP_Enter pressed with no active nucleus
        """
        if token == "Num_Lock":
            # Note: SDL2 flips KMOD_NUM on Num_Lock press; toggle preview_mode accordingly
            self.preview_mode = not numlock_on
            self.last_status_note = (
                "PREVIEW + Combinatorial ON" if self.preview_mode else "FLUENT (KP_1..9) ON"
            )
            return ("updated", None)

        if self.active is None:
            if token == "KP_Enter":
                return ("passthrough_enter", None)
            return ("noop", None)

        self.preview_mode = not numlock_on

        if token == "KP_Enter":
            glyph = self.commit_and_clear()
            return ("commit", glyph)

        if token == "KP_Subtract":
            return self._handle_undo()

        if token == "KP_Add":
            return self._handle_combination_add()

        if not self.preview_mode:
            return self._handle_fluent_token(token)
        return self._handle_preview_token(token)

    def _handle_fluent_token(self, token: str) -> tuple[str, str | None]:
        assert self.active is not None
        op = FLUENT_MARK_TOKENS.get(token)
        if op is None:
            return ("noop", None)

        # In Fluent mode, orthogonal axes stack cleanly; same-axis conflict is a strict no-op.
        axes = self.active.effective_axes(extra=op)
        if axes is None:
            self.last_status_note = "No-op (conflicting mark on axis)"
            return ("noop", None)

        onset, cadence, iota_sub = axes
        rec = self.validator.resolve(
            self.active.base, onset, cadence, iota_sub, self.active.word_position
        )
        if rec is None:
            self.last_status_note = f"No-op (illegal on {self.active.base})"
            return ("noop", None)

        # Valid! Promote any prior working_layer onto committed_layers and set new working_layer
        if self.active.working_layer is not None:
            self.active.committed_layers.append(self.active.working_layer)
        self.active.working_layer = op
        self.active.preview_override = None
        self.last_status_note = f"{rec.label} · \"{rec.cue}\""
        return ("updated", None)

    def _handle_combination_add(self) -> tuple[str, str | None]:
        assert self.active is not None
        if self.active.preview_override is not None:
            return self._commit_preview_record_to_stack(self.active.preview_override)
        if self.active.working_layer is None:
            return ("noop", None)
        axes = self.active.effective_axes()
        if axes is None:
            return ("noop", None)
        onset, cadence, iota_sub = axes
        rec = self.validator.resolve(
            self.active.base, onset, cadence, iota_sub, self.active.word_position
        )
        if rec is None:
            return ("noop", None)
        self.active.committed_layers.append(self.active.working_layer)
        self.active.working_layer = None
        self.active.combinatorial = True
        self.last_status_note = f"Layer added: {rec.glyph}"
        return ("updated", None)

    def _handle_undo(self) -> tuple[str, str | None]:
        assert self.active is not None
        if self.active.preview_override is not None:
            self.active.preview_override = None
            self.active.branch_frozen = False
            self.active.frozen_ring.clear()
            self.last_status_note = "Cleared preview override"
            return ("updated", None)
        if self.active.working_layer is not None:
            self.active.working_layer = None
            self.last_status_note = "Undid working mark"
            return ("updated", None)
        if self.active.committed_layers:
            self.active.committed_layers.pop()
            self.active.branch_frozen = False
            self.active.frozen_ring.clear()
            self.last_status_note = "Undid committed layer"
            return ("updated", None)
        return ("noop", None)

    def _commit_preview_record_to_stack(self, rec: RuleRecord) -> tuple[str, str | None]:
        assert self.active is not None
        new_layers: list[tuple[str, str | bool]] = []
        if rec.onset != "none":
            new_layers.append(("onset", rec.onset))
        if rec.cadence != "none":
            new_layers.append(("cadence", rec.cadence))
        if rec.iota_sub:
            new_layers.append(("iota_sub", True))
        if not new_layers:
            return ("noop", None)
        self.active.committed_layers = new_layers
        self.active.working_layer = None
        self.active.preview_override = None
        self.active.combinatorial = True
        self.active.branch_frozen = False
        self.active.frozen_ring.clear()
        self.last_status_note = f"Combinatorial commit: {rec.glyph} (add next axis freely)"
        return ("updated", None)

    def _handle_preview_token(self, token: str) -> tuple[str, str | None]:
        assert self.active is not None

        if token == "KP_Home":
            self.active.committed_layers.clear()
            self.active.working_layer = None
            self.active.preview_override = None
            self.active.combinatorial = False
            self.active.branch_frozen = False
            self.active.frozen_ring.clear()
            self.last_status_note = f"Reset to bare {self.active.base}"
            return ("updated", None)

        if token in ("KP_Prior", "KP_Next"):
            ring = self.current_preview_ring()
            if not ring:
                return ("noop", None)
            cur = self.current_record()
            step = -1 if token == "KP_Prior" else 1
            if cur in ring:
                idx = (ring.index(cur) + step) % len(ring)
            else:
                idx = 0 if step > 0 else len(ring) - 1
            chosen = ring[idx]
            self.active.preview_override = chosen
            self.last_status_note = f"Preview [{idx + 1}/{len(ring)}]: {chosen.label} · \"{chosen.cue}\""
            return ("updated", None)

        if token == "KP_Insert":
            rec = self.current_record()
            if rec is None or rec.series == "bare":
                # Enter combinatorial mode even from bare so Prior/Next walk all legal combinations
                self.active.combinatorial = True
                self.last_status_note = "Combinatorial mode ON"
                return ("updated", None)
            return self._commit_preview_record_to_stack(rec)

        if token == "KP_End":
            rec = self.current_record()
            if rec is None or rec.series == "bare":
                return ("noop", None)
            # Freeze selection: narrow Prior/Next ring to variations extending this record's onset/cadence
            narrowed = self.validator.legal_preview_ring(
                base=self.active.base,
                word_position=self.active.word_position,
                fixed_onset=rec.onset if rec.onset != "none" else None,
                fixed_cadence=rec.cadence if rec.cadence != "none" else None,
            )
            self.active.branch_frozen = True
            self.active.frozen_ring = narrowed if narrowed else [rec]
            self.active.preview_override = rec
            self.last_status_note = f"Selection frozen ({len(self.active.frozen_ring)} in branch)"
            return ("updated", None)

        op = PREVIEW_MARK_TOKENS.get(token)
        if op is None:
            return ("noop", None)

        if self.active.branch_frozen:
            self.active.branch_frozen = False
            self.active.frozen_ring.clear()

        # In Preview mode before KP_Insert, tapping another mark replaces working_layer cleanly
        # so the learner can audition Smooth vs Rough or Grave vs Acute freely;
        # after KP_Insert commits an axis, conflicting same-axis marks are strict no-ops.
        saved_working = self.active.working_layer
        self.active.working_layer = None
        axes = self.active.effective_axes(extra=op)
        if axes is None:
            self.active.working_layer = saved_working
            self.last_status_note = "No-op (already committed on axis)"
            return ("noop", None)

        onset, cadence, iota_sub = axes
        rec = self.validator.resolve(
            self.active.base, onset, cadence, iota_sub, self.active.word_position
        )
        if rec is None:
            self.active.working_layer = saved_working
            self.last_status_note = f"No-op (illegal on {self.active.base})"
            return ("noop", None)

        self.active.working_layer = op
        self.active.preview_override = None
        self.last_status_note = f"Preview: {rec.label} · \"{rec.cue}\""
        return ("updated", None)

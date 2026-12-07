"""Single-sourced JSONL validator for BREATH_CADENCE_MATRIX.md."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

RULES_DIR = Path(__file__).resolve().parent / "rules"

LETTER_FILES = (
    "alpha.jsonl",
    "epsilon.jsonl",
    "eta.jsonl",
    "iota.jsonl",
    "omicron.jsonl",
    "upsilon.jsonl",
    "omega.jsonl",
    "rho.jsonl",
)

ONSETS_3X3 = ("smooth", "rough", "diaeresis")
CADENCES_3X3 = ("grave", "circumflex", "acute")

DIPHTHONG_FIRST_BASES = frozenset({"α", "ε", "η", "ο", "Α", "Ε", "Η", "Ο"})


@dataclass(frozen=True)
class RuleRecord:
    letter: str
    case: str
    base: str
    glyph: str
    cp: str
    onset: str
    cadence: str
    iota_sub: bool
    series: str
    allowed_positions: tuple[str, ...]
    cue: str
    label: str

    def allows_position(self, word_position: str) -> bool:
        if "any" in self.allowed_positions:
            return True
        return word_position in self.allowed_positions


class MatrixValidator:
    """Loads rules/*.jsonl and serves Fluent taps, KP_Add stacking, and Preview rings."""

    def __init__(self, rules_dir: Path = RULES_DIR) -> None:
        self.rules_dir = rules_dir
        self._by_tuple: dict[tuple[str, str, str, bool], RuleRecord] = {}
        self._by_base: dict[str, list[RuleRecord]] = {}
        self._by_glyph: dict[str, RuleRecord] = {}
        self._load()

    def _load(self) -> None:
        for fname in LETTER_FILES:
            path = self.rules_dir / fname
            with path.open("r", encoding="utf-8") as f:
                for raw in f:
                    raw = raw.strip()
                    if not raw:
                        continue
                    d = json.loads(raw)
                    rec = RuleRecord(
                        letter=d["letter"],
                        case=d["case"],
                        base=d["base"],
                        glyph=d["glyph"],
                        cp=d["cp"],
                        onset=d["onset"],
                        cadence=d["cadence"],
                        iota_sub=bool(d["iota_sub"]),
                        series=d["series"],
                        allowed_positions=tuple(d["allowed_positions"]),
                        cue=d["cue"],
                        label=d["label"],
                    )
                    key = (rec.base, rec.onset, rec.cadence, rec.iota_sub)
                    self._by_tuple[key] = rec
                    self._by_base.setdefault(rec.base, []).append(rec)
                    self._by_glyph[rec.glyph] = rec

    def is_composable_base(self, ch: str) -> bool:
        return ch in self._by_base

    def record_for_glyph(self, glyph: str) -> RuleRecord | None:
        return self._by_glyph.get(glyph)

    def bare_record(self, base: str) -> RuleRecord | None:
        return self._by_tuple.get((base, "none", "none", False))

    def resolve(
        self,
        base: str,
        onset: str = "none",
        cadence: str = "none",
        iota_sub: bool = False,
        word_position: str = "initial",
    ) -> RuleRecord | None:
        rec = self._by_tuple.get((base, onset, cadence, iota_sub))
        if rec is None:
            return None
        if not rec.allows_position(word_position):
            return None
        return rec

    def grid_3x3(
        self,
        base: str,
        iota_sub: bool = False,
        word_position: str = "initial",
    ) -> dict[tuple[str, str], RuleRecord | None]:
        """Return {(cadence, onset): RuleRecord | None} for the 3x3 HUD."""
        out: dict[tuple[str, str], RuleRecord | None] = {}
        for cad in CADENCES_3X3:
            for ons in ONSETS_3X3:
                out[(cad, ons)] = self.resolve(base, ons, cad, iota_sub, word_position)
        return out

    def series1_medial(
        self,
        base: str,
        iota_sub: bool = False,
        word_position: str = "initial",
    ) -> dict[str, RuleRecord | None]:
        return {
            cad: self.resolve(base, "none", cad, iota_sub, word_position)
            for cad in CADENCES_3X3
        }

    def series2_onset(
        self,
        base: str,
        iota_sub: bool = False,
        word_position: str = "initial",
    ) -> dict[str, RuleRecord | None]:
        return {
            ons: self.resolve(base, ons, "none", iota_sub, word_position)
            for ons in ONSETS_3X3
        }

    def legal_preview_ring(
        self,
        base: str,
        word_position: str = "initial",
        fixed_onset: str | None = None,
        fixed_cadence: str | None = None,
        fixed_iota: bool | None = None,
        series_filter: str | None = None,
    ) -> list[RuleRecord]:
        """Return ordered list of strictly legal non-bare records matching active constraints."""
        candidates: list[RuleRecord] = []
        for rec in self._by_base.get(base, []):
            if rec.series == "bare":
                continue
            if not rec.allows_position(word_position):
                continue
            if fixed_onset is not None and rec.onset != fixed_onset:
                continue
            if fixed_cadence is not None and rec.cadence != fixed_cadence:
                continue
            if fixed_iota is not None and rec.iota_sub != fixed_iota:
                continue
            if series_filter is not None and rec.series != series_filter:
                continue
            candidates.append(rec)
        return candidates

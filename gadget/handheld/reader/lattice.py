"""3x3 Breath x Cadence + KP_2 Iota Subscript composition engine for GPi & Keypad."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import unicodedata

def _default_rules_dirs() -> list[Path]:
    dirs = [Path("/opt/gpi-reader/rules")]
    here = Path(__file__).resolve()
    if len(here.parents) > 3:
        dirs.append(here.parents[3] / "ottentos" / "editor" / "rules")
    return dirs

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

BASES_ORDER = ("α", "ε", "η", "ι", "ο", "υ", "ω", "ρ")
ONSETS_3X3 = ("smooth", "rough", "diaeresis")
CADENCES_3X3 = ("grave", "circumflex", "acute")


@dataclass(frozen=True)
class LatticeRecord:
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

    def allows_position(self, word_position: str = "initial") -> bool:
        return "any" in self.allowed_positions or word_position in self.allowed_positions


class PolytonicLattice:
    """Loads Ottentos JSONL rules and supports both KP_* tokens and D-Pad 3x3 navigation."""

    def __init__(self, rules_dir: Path | None = None) -> None:
        if rules_dir is None:
            for cand in _default_rules_dirs():
                if cand.is_dir():
                    rules_dir = cand
                    break
        if rules_dir is None or not rules_dir.is_dir():
            raise FileNotFoundError("Could not locate Ottentos rules/*.jsonl directory")
        self.rules_dir = rules_dir
        self._by_tuple: dict[tuple[str, str, str, bool], LatticeRecord] = {}
        self._by_base: dict[str, list[LatticeRecord]] = {}
        self._by_glyph: dict[str, LatticeRecord] = {}
        self._load()

        # Interactive state for handheld 3x3 overlay + search query buffer
        self.base_idx: int = 0
        self.word_position: str = "initial"
        self.onset: str = "none"
        self.cadence: str = "none"
        self.iota_sub: bool = False
        self.grid_row: int = 2  # 0=grave, 1=circumflex, 2=acute
        self.grid_col: int = 0  # 0=smooth, 1=rough, 2=diaeresis
        self.query_buffer: str = ""
        self.status_note: str = "Select vowel (L/R), move 3x3 grid (D-Pad), A=Insert, Y=Iota Sub"

    def _load(self) -> None:
        for fname in LETTER_FILES:
            p = self.rules_dir / fname
            with p.open("r", encoding="utf-8") as fh:
                for raw in fh:
                    raw = raw.strip()
                    if not raw:
                        continue
                    d = json.loads(raw)
                    rec = LatticeRecord(
                        letter=d["letter"],
                        case=d["case"],
                        base=d["base"],
                        glyph=unicodedata.normalize("NFC", d["glyph"]),
                        cp=d["cp"],
                        onset=d["onset"],
                        cadence=d["cadence"],
                        iota_sub=bool(d["iota_sub"]),
                        series=d["series"],
                        allowed_positions=tuple(d["allowed_positions"]),
                        cue=d["cue"],
                        label=d["label"],
                    )
                    self._by_tuple[(rec.base, rec.onset, rec.cadence, rec.iota_sub)] = rec
                    self._by_base.setdefault(rec.base, []).append(rec)
                    self._by_glyph[rec.glyph] = rec

    @property
    def current_base(self) -> str:
        return BASES_ORDER[self.base_idx]

    def lookup_glyph(self, glyph: str) -> LatticeRecord | None:
        return self._by_glyph.get(unicodedata.normalize("NFC", glyph))

    def resolve(
        self,
        base: str,
        onset: str = "none",
        cadence: str = "none",
        iota_sub: bool = False,
        word_position: str = "initial",
    ) -> LatticeRecord | None:
        rec = self._by_tuple.get((base, onset, cadence, iota_sub))
        if rec is None or not rec.allows_position(word_position):
            return None
        return rec

    def bare_record(self, base: str | None = None) -> LatticeRecord | None:
        b = base or self.current_base
        return self._by_tuple.get((b, "none", "none", False))

    def current_record(self) -> LatticeRecord | None:
        return self.resolve(
            self.current_base, self.onset, self.cadence, self.iota_sub, self.word_position
        ) or self.bare_record()

    def grid_3x3(self, base: str | None = None, iota_sub: bool | None = None) -> dict[tuple[str, str], LatticeRecord | None]:
        b = base or self.current_base
        sub = self.iota_sub if iota_sub is None else iota_sub
        out: dict[tuple[str, str], LatticeRecord | None] = {}
        for cad in CADENCES_3X3:
            for ons in ONSETS_3X3:
                out[(cad, ons)] = self.resolve(b, ons, cad, sub, self.word_position)
        return out

    def legal_candidates(self, base: str | None = None) -> list[LatticeRecord]:
        b = base or self.current_base
        return [
            rec for rec in self._by_base.get(b, [])
            if rec.allows_position(self.word_position)
        ]

    def cycle_base(self, delta: int) -> None:
        self.base_idx = (self.base_idx + delta) % len(BASES_ORDER)
        self.onset = "none"
        self.cadence = "none"
        self.iota_sub = False
        rec = self.current_record()
        if rec:
            self.status_note = f"Base {rec.glyph} ({rec.letter}) — \"{rec.cue}\""

    def move_grid(self, drow: int, dcol: int) -> None:
        self.grid_row = (self.grid_row + drow) % 3
        self.grid_col = (self.grid_col + dcol) % 3
        cand_cad = CADENCES_3X3[self.grid_row]
        cand_ons = ONSETS_3X3[self.grid_col]
        rec = self.resolve(self.current_base, cand_ons, cand_cad, self.iota_sub, self.word_position)
        if rec is not None:
            self.onset = cand_ons
            self.cadence = cand_cad
            self.status_note = f"{rec.glyph} ({rec.cp}) · {rec.label} · \"{rec.cue}\""
        else:
            # Try single-axis fallback if full cell is phonotactically illegal (e.g. circumflex on ε/ο or rho)
            rec_ons = self.resolve(self.current_base, cand_ons, "none", self.iota_sub, self.word_position)
            rec_cad = self.resolve(self.current_base, "none", cand_cad, self.iota_sub, self.word_position)
            if dcol != 0 and rec_ons is not None:
                self.onset = cand_ons
                self.cadence = "none"
                self.status_note = f"{rec_ons.glyph} · {rec_ons.label} (full cell illegal on {self.current_base})"
            elif drow != 0 and rec_cad is not None:
                self.onset = "none"
                self.cadence = cand_cad
                self.status_note = f"{rec_cad.glyph} · {rec_cad.label} (full cell illegal on {self.current_base})"
            else:
                self.status_note = f"Strict no-op: {cand_ons}+{cand_cad} illegal on {self.current_base}"

    def apply_kp_token(self, token: str) -> LatticeRecord | None:
        """Apply an Ottentos KP_* mark token orthogonally; illegal combinations are strict no-ops."""
        new_ons, new_cad, new_sub = self.onset, self.cadence, self.iota_sub
        if token in ("KP_4", "KP_Left"):
            new_cad = "grave" if self.cadence != "grave" else "none"
        elif token in ("KP_8", "KP_Up"):
            new_cad = "circumflex" if self.cadence != "circumflex" else "none"
        elif token in ("KP_6", "KP_Right"):
            new_cad = "acute" if self.cadence != "acute" else "none"
        elif token == "KP_Divide":
            new_ons = "smooth" if self.onset != "smooth" else "none"
        elif token == "KP_Multiply":
            new_ons = "rough" if self.onset != "rough" else "none"
        elif token in ("KP_5", "KP_Begin"):
            new_ons = "diaeresis" if self.onset != "diaeresis" else "none"
        elif token in ("KP_2", "KP_Down"):
            new_sub = not self.iota_sub
        elif token in ("KP_Subtract", "KP_Home"):
            self.onset, self.cadence, self.iota_sub = "none", "none", False
            rec = self.current_record()
            if rec:
                self.status_note = f"Reset to bare {rec.glyph}"
            return rec
        else:
            return None

        rec = self.resolve(self.current_base, new_ons, new_cad, new_sub, self.word_position)
        if rec is None:
            self.status_note = f"Strict no-op: illegal mark ({token}) on {self.current_base}"
            return None
        self.onset, self.cadence, self.iota_sub = new_ons, new_cad, new_sub
        self.status_note = f"{rec.glyph} ({rec.cp}) · {rec.label} · \"{rec.cue}\""
        return rec

    def commit_to_query(self) -> str:
        rec = self.current_record()
        glyph = rec.glyph if rec is not None else self.current_base
        self.query_buffer = unicodedata.normalize("NFC", self.query_buffer + glyph)
        self.word_position = "medial"
        self.onset, self.cadence, self.iota_sub = "none", "none", False
        return glyph

    def backspace_query(self) -> None:
        if self.query_buffer:
            self.query_buffer = self.query_buffer[:-1]
        if not self.query_buffer:
            self.word_position = "initial"

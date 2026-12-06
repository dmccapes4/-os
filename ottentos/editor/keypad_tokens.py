"""SDL2 / Pygame scancode + KMOD_NUM resolver for Ottentos keypad & Greek Simple."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
import pygame

RULES_DIR = Path(__file__).resolve().parent / "rules"

# Numpad scancodes whose keysym changes when NUM_LOCK (KMOD_NUM) flips
_NUMPAD_DUAL_BY_SCANCODE: dict[int, tuple[str, str]] = {
    # scancode: (token_when_numlock_ON, token_when_numlock_OFF)
    pygame.KSCAN_KP_0: ("KP_0", "KP_Insert"),
    pygame.KSCAN_KP_1: ("KP_1", "KP_End"),
    pygame.KSCAN_KP_2: ("KP_2", "KP_Down"),
    pygame.KSCAN_KP_3: ("KP_3", "KP_Next"),
    pygame.KSCAN_KP_4: ("KP_4", "KP_Left"),
    pygame.KSCAN_KP_5: ("KP_5", "KP_Begin"),
    pygame.KSCAN_KP_6: ("KP_6", "KP_Right"),
    pygame.KSCAN_KP_7: ("KP_7", "KP_Home"),
    pygame.KSCAN_KP_8: ("KP_8", "KP_Up"),
    pygame.KSCAN_KP_9: ("KP_9", "KP_Prior"),
    pygame.KSCAN_KP_PERIOD: ("KP_Decimal", "KP_Delete"),
}

# Perimeter numpad scancodes invariant across NUM_LOCK
_NUMPAD_INVARIANT_BY_SCANCODE: dict[int, str] = {
    pygame.KSCAN_KP_DIVIDE: "KP_Divide",
    pygame.KSCAN_KP_MULTIPLY: "KP_Multiply",
    pygame.KSCAN_KP_MINUS: "KP_Subtract",
    pygame.KSCAN_KP_PLUS: "KP_Add",
    pygame.KSCAN_KP_ENTER: "KP_Enter",
}

ALL_KEYPAD_SCANCODES: frozenset[int] = frozenset(
    set(_NUMPAD_DUAL_BY_SCANCODE)
    | set(_NUMPAD_INVARIANT_BY_SCANCODE)
    | {pygame.KSCAN_NUMLOCKCLEAR, pygame.KSCAN_KP_EQUALS}
)


@dataclass(frozen=True)
class GreekKeyMapping:
    scancode: int
    unshifted: str
    shifted: str
    role: str


def is_keypad_scancode(scancode: int) -> bool:
    return scancode in ALL_KEYPAD_SCANCODES


def is_multi_key(scancode: int, key: int) -> bool:
    """Detect MULTI_KEY (Right Ctrl via compose:rctrl, or X11 Multi_key 0xFF20)."""
    return scancode == pygame.KSCAN_RCTRL or key in (pygame.K_RCTRL, pygame.K_MODE, 0xFF20)


def resolve_keypad_token(scancode: int, numlock_on: bool) -> str | None:
    """Return canonical BREATH_CADENCE_MATRIX token for a numpad scancode, or None."""
    if scancode == pygame.KSCAN_NUMLOCKCLEAR:
        return "Num_Lock"
    if scancode in _NUMPAD_INVARIANT_BY_SCANCODE:
        return _NUMPAD_INVARIANT_BY_SCANCODE[scancode]
    pair = _NUMPAD_DUAL_BY_SCANCODE.get(scancode)
    if pair is not None:
        return pair[0] if numlock_on else pair[1]
    return None


def load_gr_simple_keymap(rules_dir: Path = RULES_DIR) -> dict[int, GreekKeyMapping]:
    """Load exact XKB Greek (simple) scancode table from rules/keymap_gr_simple.jsonl."""
    table: dict[int, GreekKeyMapping] = {}
    path = rules_dir / "keymap_gr_simple.jsonl"
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            sc = getattr(pygame, row["scancode_name"])
            table[sc] = GreekKeyMapping(
                scancode=sc,
                unshifted=row["unshifted"],
                shifted=row["shifted"],
                role=row["role"],
            )
    return table

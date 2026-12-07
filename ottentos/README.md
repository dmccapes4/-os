# `ottentos/` — Polytonic Greek Keypad Editor

Standalone SDL2 (`pygame`) polytonic Greek editor implementing the orthogonal **3×3 Onset × Cadence** and iota-subscript keypad composition model specified in [`BREATH_CADENCE_MATRIX.md`](BREATH_CADENCE_MATRIX.md).

## Directory layout

```text
BREATH_CADENCE_MATRIX.md         Phonotactic 3x3 Onset x Cadence & Num_Lock keypad specification
editor/
  main.py                        SDL2 / Pygame event loop, keypad TEXTINPUT guard, and --selfcheck mode
  state_machine.py               Stateful vowel/rho composition engine (fluent & Num_Lock preview banks)
  validator.py                   Single-sourced JSONL matrix validator (illegal combinations are strict no-op)
  keypad_tokens.py               USB HID scancode + KMOD_NUM resolver (KP_0..9 vs KP_Insert..Prior)
  buffer.py                      Multi-line UTF-8 NFC text buffer with word-final sigma handling
  ui_renderer.py                 Toolbar, inverted active preview cell, and candidate strip renderer
  build_rules.py                 Generator producing the per-letter JSONL phonotactic rule tables
  rules/                         Per-nucleus JSONL composition tables (alpha..omega, rho, keymap_gr_simple)
  tests/test_matrix_validator.py Unit & state-machine test suite covering BREATH_CADENCE_MATRIX.md
  run                            Launcher script invoking editor/.venv/bin/python3 main.py
  selfcheck_preview.png          Headless self-check reference render
```

## Setup and usage

Create a virtual environment with `pygame-ce` and `pytest`, then run the editor or test suite:

```sh
python3 -m venv ottentos/editor/.venv
ottentos/editor/.venv/bin/python -m pip install pygame-ce pytest
./ottentos/editor/run
ottentos/editor/.venv/bin/pytest ottentos/editor/tests/test_matrix_validator.py
```

Regenerate the JSONL rule tables from `build_rules.py` or render a headless verification frame:

```sh
python3 ottentos/editor/build_rules.py
SDL_VIDEODRIVER=dummy ./ottentos/editor/run --selfcheck ottentos/editor/selfcheck_preview.png
```

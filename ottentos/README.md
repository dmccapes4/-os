# `ottentos/` — Polytonic Greek Keypad Editor & Study Workbench

Standalone SDL2 (`pygame`) polytonic Greek editor and linguistic study workbench implementing the orthogonal **3×3 Onset × Cadence** and iota-subscript keypad composition model specified in [`BREATH_CADENCE_MATRIX.md`](BREATH_CADENCE_MATRIX.md).

## Capabilities

- **3×3 Onset × Cadence keypad composition (`state_machine.py`, `validator.py`, `keypad_tokens.py`):** Maps smooth (`/`), rough (`*`), and diaeresis (`5`) onsets orthogonally against grave (`4`), circumflex (`8`), and acute (`6`) cadences, plus iota subscript (`2`). Illegal phonotactic pairings are strict no-ops across both fluent (`Num_Lock` on) and preview (`Num_Lock` off) banks.
- **Word / section / line cursor navigation & copy (`buffer.py`, `main.py`):** Supports character, word, and paragraph/section cursor granularity (`F2`), multi-word selection (`Pick Words`), clipboard copy, and persistent UTF-8 NFC editing with automatic word-final sigma (`σ` → `ς`).
- **Spoken Greek & 15-accent interactive tutorial (`audio_and_llm.py`, `build_accent_narrations.py`):** Instant local eSpeak-NG synthesis (`libespeak-ng.so.1` via `ctypes`), cached ElevenLabs `eleven_multilingual_v2` narration (`F8`), pre-built spoken cards covering all 15 Attic/Koine accent & breathing combinations (`audio_accents/`, `rules/accent_narrations.jsonl`), and microphone speech-to-Greek capture (`F6`, PipeWire/ALSA + local `faster-whisper` when installed).
- **Lexical & morphological study feed (`logeion_client.py`, `morphgnt_index.py`, `study_store.py`):** Queries UChicago Logeion classical lexica (LSJ, Middle Liddell, Autenrieth, Abbott-Smith) with rate-limited local caching, indexes MorphGNT SBLGNT surface parses and lemmas when available locally, runs optional local Ollama (`qwen3:8b` / `llama3.2:3b`) syllable/phonetic analysis, and stores entries in a searchable study feed.

## Directory layout

```text
BREATH_CADENCE_MATRIX.md         Phonotactic 3x3 Onset x Cadence & Num_Lock keypad specification
editor/
  main.py                        SDL2 / Pygame event loop, keypad TEXTINPUT guard, modals, and --selfcheck
  state_machine.py               Stateful vowel/rho composition engine (fluent & Num_Lock preview banks)
  validator.py                   Single-sourced JSONL matrix validator (illegal combinations are strict no-op)
  keypad_tokens.py               USB HID scancode + KMOD_NUM resolver (KP_0..9 vs KP_Insert..Prior)
  buffer.py                      Multi-line UTF-8 NFC buffer, char/word/section navigation, word-final sigma
  ui_renderer.py                 Toolbar, 3x3 lattice HUD, study feed drawer, and lexicon/accent modals
  audio_and_llm.py               libespeak-ng ctypes TTS, ElevenLabs caching, local Ollama, and mic STT
  logeion_client.py              Rate-limited UChicago Logeion dictionary & morphological parse client
  morphgnt_index.py              Diacritic-insensitive Greek/phonetic indexer for MorphGNT & conceptual lexica
  study_store.py                 Background worker queue and persistent newest-first study feed
  build_rules.py                 Generator producing the per-letter JSONL phonotactic rule tables
  build_accent_narrations.py     Generator for rules/accent_narrations.jsonl and 15 accent tutorial WAVs
  audio_accents/                 Pre-rendered WAV narrations for all 15 polytonic accent/breathing forms
  rules/                         Per-nucleus JSONL composition tables + accent_narrations.jsonl
  tests/                         Unit & integration suites (matrix validator, navigation, copy, study store)
  requirements.txt               Python dependencies for editor/.venv
  run                            Launcher script invoking editor/.venv/bin/python3 main.py
  selfcheck_preview.png          Headless self-check reference render
  data/                          Gitignored local runtime cache (Logeion/MorphGNT JSON + synthesized WAVs)
```

## Setup and usage

Create the editor virtual environment and install dependencies:

```sh
python3 -m venv ottentos/editor/.venv
ottentos/editor/.venv/bin/python -m pip install -r ottentos/editor/requirements.txt
```

Launch the editor or run the full test suite:

```sh
./ottentos/editor/run
ottentos/editor/.venv/bin/pytest ottentos/editor/tests/
```

Regenerate the JSONL rule tables or render headless verification frames:

```sh
ottentos/editor/.venv/bin/python ottentos/editor/build_rules.py
SDL_VIDEODRIVER=dummy ./ottentos/editor/run --selfcheck ottentos/editor/selfcheck_preview.png
```

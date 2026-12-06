# Game Plan · Ottentos Pygame Polytonic Editor

**Filed:** 2026-12-05  
**Callsign:** `VOLHALLIR` 🪟  
**Spec Source of Truth:** `BREATH_CADENCE_MATRIX.md`  
**Host Verified:** `heuristic-friction` (`X11`, `/snap/bin/uv` + `python3 -m venv` available, polytonic fonts `FiraMono-Regular.otf`, `DejaVuSansMono.ttf`, and `FiraSans-Regular.otf` verified on disk for full `U+1F00–U+1FFF` coverage)

---

## 1. Why Pygame Solves Every Friction Point Cleanly

Moving out of Cosmic Terminal into our own standalone `pygame-ce` (SDL2) window eliminates every middleman at once:

- **No terminal emulator filtering `NUM_LOCK` or rewriting escape sequences:** Our window receives hardware `KEYDOWN` and `KEYUP` events directly from X11 via SDL2.
- **No D-Bus, no `gsettings`, no `xdotool`, no `numlockx`, no global X11 keyboard grabs:** Other apps, `Super`, and Pop!_OS shortcuts are untouched.
- **Zero `sudo`:** `pygame-ce` installs inside a project-local `.venv` (`kyrios-os/ottentos/editor/.venv`) via `uv` in user space.
- **Pixel-accurate Inverted Preview Cell & Top Toolbar:** Breathing curls (`᾿` vs. `῾`), circumflexes (`ῆ`), and iota subscripts (`ῇ`, `ᾧ`) can be scaled dynamically (`A-` / `A+` in the toolbar up to `32–36 px`) using verified system OpenType fonts (`Fira Mono` / `DejaVu Sans Mono`) so marks are effortless to see while learning.

---

## 2. Raw Key & `NUM_LOCK` Pipeline (`<KP_1..9>` vs. `<KP_End..Prior>`)

Here is the exact SDL2/Pygame input architecture so there are zero surprises when typing:

1. **Direct Scancode + `KMOD_NUM` Resolution (`keypad_tokens.py`):**
   Every `pygame.KEYDOWN` carries both the physical USB HID `event.scancode` (`83` for `Num_Lock`, `84..99` for the 16 numpad keys) and the live hardware lock bit `bool(event.mod & pygame.KMOD_NUM)`. Our token resolver translates `(scancode, numlock_on)` into the exact token names from `num_lock_bindings.txt` and `BREATH_CADENCE_MATRIX.md`:
   - **`KMOD_NUM` ON (`Fluent` bank):**
     - Digits & dot: `KP_0`, `KP_1`, `KP_2`, `KP_3`, `KP_4`, `KP_5`, `KP_6`, `KP_7`, `KP_8`, `KP_9`, `KP_Decimal`
     - Perimeter keys: `KP_Divide`, `KP_Multiply`, `KP_Subtract`, `KP_Add`, `KP_Enter`
   - **`KMOD_NUM` OFF (`Preview / Navigation` bank):**
     - `0` → `KP_Insert` · `.` → `KP_Delete`
     - `1` → `KP_End` · `2` → `KP_Down` · `3` → `KP_Next`
     - `4` → `KP_Left` · `5` → `KP_Begin` · `6` → `KP_Right`
     - `7` → `KP_Home` · `8` → `KP_Up` · `9` → `KP_Prior`
     - Perimeter keys (unchanged by `NUM_LOCK`): `KP_Divide`, `KP_Multiply`, `KP_Subtract`, `KP_Add`, `KP_Enter`
   - **`Num_Lock` key itself (`scancode 83`, `pygame.K_NUMLOCK`):** Fires a dedicated `"Num_Lock"` token on press, flipping the active vowel into `PREVIEW = True` when toggled off during composition (and updating the Top Toolbar badge immediately).

2. **Critical SDL2 `TEXTINPUT` Guard (Preventing Stray `'4'`, `'/'`, `'+'` Characters):**
   In SDL2/Pygame, pressing `KP_4` with `NUM_LOCK` ON emits `KEYDOWN` (`scancode=92`) followed immediately by a `TEXTINPUT` event (`text="4"`). Our event loop intercepts all keypad scancodes (`83..99`) exclusively in the Ottentos Keypad Router and **drops any `TEXTINPUT` originating from a keypad scancode** whenever Ottentos compose is armed — so `KP_4`, `KP_Divide`, `KP_Multiply`, `KP_Add`, and `KP_Subtract` never leak ASCII digits or math symbols into your Greek text.

3. **`MULTI_KEY` & Main Keyboard (`Greek Simple` `gr+simple` + Smart Sigma):**
   - **`MULTI_KEY`:** Detects physical `Right Ctrl` (`SDL_SCANCODE_RCTRL = 228`, matching your `compose:rctrl` key even when XKB maps its keysym to `Multi_key`), plus a clickable `[Compose]` button in the Top Toolbar (and configurable chord if you want an additional trigger).
   - **Main Letters:** Works seamlessly whether Pop!_OS is currently switched to `gr+simple` (`TEXTINPUT` delivers `α..ω` directly) **or** `us` (internal `gr+simple` scancode mapper translates QWERTY positions to `Greek Simple` when the Toolbar `[GRK]` pill is active).
   - **Reversible Smart Sigma (`s` → `σ` / `ς`):** Typing `s`/`σ` inserts `σ`; hitting `Space`, punctuation, `Enter`, or moving the cursor converts word-final `σ` to `ς`, and backspacing to append more Greek letters re-opens `ς` back into medial `σ`.

---

## 3. Window Layout & Top Toolbar Design

Default window size `1180 × 760` (freely resizable, 60 fps dirty/smooth redraw):

```
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ [New] [Open] [Save] [Copy] │ [COMPOSE: ON] [NUMLOCK: PREVIEW] [gr+simple · Smart ς] [A-][A+] │ ← Top Toolbar (46px)
├────────────────────────────────────────────────────────────┬─────────────────────────────────┤
│  1 │ ἐν ἀρχῇ ἦν ὁ λόγος, καὶ ὁ λόγος ἦν πρὸς τὸν θεόν,     │  ACTIVE NUCLEUS: η  (eta, long) │
│  2 │ καὶ θεὸς ἦν ὁ λ█                                      │  Stack: [ rough (῾) ]           │
│  3 │                └── Inverted Compose Cell [ ἥ ]        │  Pending: acute (΄) → ἥ ("HAY") │
│  4 │                    ‹ ἡ · [ἥ] · ἣ · ἧ · ᾑ · ᾕ ›        │                                 │
│  5 │                                                       │   3×3 ONSET × CADENCE LATTICE   │
│  6 │                                                       │         Sm(/)  Ro(*)  Dia(5)    │
│  7 │                                                       │  Grv(4) [ ἢ ]  [ ἣ ]  [ — ]     │
│  8 │                                                       │  Cir(8) [ ἦ ]  [ ἧ ]  [ — ]     │
│  9 │                                                       │  Acu(6) [ ἤ ]  [■ἥ■]  [ — ]     │
│ 10 │                                                       │                                 │
│ 11 │                                                       │  Series 1 (Medial): ὴ · ῆ · ή   │
│ 12 │                                                       │  Series 2 (Onset) : ἠ · ἡ · —   │
│ 13 │                                                       │  KP_2 Subscript   : ῃ → [ ᾕ ]   │
├────┴───────────────────────────────────────────────────────┴─────────────────────────────────┤
│Glyph: ἥ (U+1F25) · eta, rough + acute · "HAY" │ Mode: Combinatorial │ Key: <KP_Right> (KMOD=0)│ ← Status Bar (28px)
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```

### Top Toolbar Controls (`toolbar.py`)
- **`[New]` / `[Open]` / `[Save]` (`Ctrl+S`) / `[Copy]`:** Standard UTF-8 `.gk` / `.txt` file I/O (default workspace folder `kyrios-os/ottentos/notes/`) plus one-click copy of the buffer or selection to the system X11 clipboard.
- **`[COMPOSE: ARMED / IDLE]`:** Clickable pill synced to `MULTI_KEY` (`Right Ctrl`).
- **`[NUMLOCK: FLUENT (KP_1..9)]` ↔ `[NUMLOCK: PREVIEW (KP_Nav)]`:** Live indicator synced directly to `pygame.key.get_mods() & pygame.KMOD_NUM` — amber when Fluent (`KMOD_NUM = 1`), cyan when Preview/Navigation (`KMOD_NUM = 0`).
- **`[gr+simple · Smart ς]`:** Toggle Smart Sigma (`σ ↔ ς`) or switch between `Greek Simple` and raw English typing (`F4`) for inline study notes.
- **`[3×3 HUD]` (`F3`):** Show or hide the right-hand `3×3` Breath × Cadence Matrix panel when you want a pure distraction-free page.
- **`[A-]` `[26px]` `[A+]` & `[Theme]`:** Live font-size zoom (`16 px` to `40 px`) and Dark Slate / Warm Parchment toggle.

---

## 4. Exact Implementation of `BREATH_CADENCE_MATRIX.md` State Machine

All three execution paths — **Fluent taps**, **`KP_Add` stacking**, and **Preview rings** — call one single validator (`validator.py`) backed exclusively by `editor/rules/*.jsonl`.

### 4.1 Per-Vowel Active Cell State (`ComposeState`)
When `<vowel>` (`α, ε, η, ι, ο, υ, ω`, uppercase `Α..Ω`, or `ρ/Ρ`) enters composition:
- `base`: base vowel character & case (`"η"`, `"lower"`)
- `word_position`: `"initial"`, `"diphthong_second"` (when `υ` or `ι` follows word-initial bare `α, ε, η, ο`), `"medial_geminate_rho"` (for `ῤῥ`), or `"medial"`
- `committed_stack`: ordered list of committed operations from `KP_Add` / `KP_Insert`, e.g. `[("onset", "rough"), ("cadence", "acute"), ("iota_sub", True)]`
- `preview_candidate`: uncommitted preview layer when `PREVIEW = True`
- `preview_ring`: ordered tuple of **strictly legal** glyphs for `KP_Prior` / `KP_Next` cycling
- `branch_frozen`: `bool` toggled by `KP_End` (narrows `Prior`/`Next` cycling to the selected branch)

### 4.2 Exact Key Semantics (`BREATH_CADENCE_MATRIX.md` §Keypad & §Interaction Modes)

1. **Fluent Path (`KMOD_NUM = 1` → `KP_0..9` tokens, `PREVIEW = False`):**
   - **Cadence row (`KP_4` = Grave, `KP_8` = Circumflex, `KP_6` = Acute):**
     - With onset empty → applies *Series 1* medial cadence (`ὰ, ᾶ, ά`); if illegal (`KP_8` on short `ε, ο`) → **strict no-op** (cell unchanged, zero flicker).
     - With onset already active/committed → resolves the `3×3` `onset × cadence` cell (`ἂ..ἅ`, `ῒ/ΐ`, `ῢ/ΰ`); if cell is `—` (`circumflex ∧ diaeresis`, etc.) → **strict no-op**.
   - **Onset column (`KP_Divide` = Smooth `᾿`, `KP_Multiply` = Rough `῾`, `KP_5` = Diaeresis `¨`):**
     - With cadence empty → applies *Series 2* onset-only (`ἀ, ἁ, ϊ/ϋ`, `ῥ` on `ρ`); if illegal (`KP_Divide` on word-initial `υ`, `KP_5` off `ι, υ`, two onsets on one nucleus) → **strict no-op**.
     - With cadence already active/committed → resolves the `3×3` cell (order-independent!).
   - **Orthogonal Subscript (`KP_2`):**
     - Applies `iota_sub: true` on long `α, η, ω` across Series 1 (`ῃ, ῄ, ῂ, ῇ`), Series 2 (`ᾐ, ᾑ`), or `3×3` (`ᾒ..ᾗ`); strict **no-op** on `ε, ι, ο, υ`.
   - **Stack Controls (`KP_Add`, `KP_Subtract`, `KP_Enter`):**
     - `KP_Add` (`+`): Commits the current pending layer onto `committed_stack` (strict **no-op** if illegal or nothing pending).
     - `KP_Subtract` (`-`): Pops the last committed layer off `committed_stack`, restoring the exact prior legal glyph on the inverted cell.
     - `KP_Enter`: Emits the composed glyph into the text buffer, advances the caret, and leaves `compose_armed = True` ready for the next vowel. *(Typing the next consonant, `Space`, or punctuation in Fluent mode also commits cleanly so continuous word typing never drops keystrokes.)*

2. **Preview + Combinatorial Path (`NUM_LOCK` toggled off → `KMOD_NUM = 0`, `PREVIEW = True`):**
   - `KP_Home` (`7`): Resets active cell back to the bare vowel (`committed_stack.clear()`, `preview_candidate = None`, `branch_frozen = False`).
   - `KP_Left` (`4` Grave), `KP_Up` (`8` Circumflex), `KP_Right` (`6` Acute), `KP_Down` (`2` Iota Subscript), `KP_Begin` (`5` Diaeresis), `KP_Divide` (Smooth), `KP_Multiply` (Rough):
     - Validates against `committed_stack` + active vowel; if legal, updates the **inverted-color cell** in place and builds the matching legal `preview_ring`; if illegal (`—`), **strict no-op**.
   - `KP_Prior` (`9`) / `KP_Next` (`3`):
     - Steps backward / forward around `preview_ring` (containing **only** legal outcomes for this vowel and stack — illegal `3×3` slots are omitted completely).
   - `KP_Insert` (`0`):
     - Commits `preview_candidate` onto `committed_stack` and enters **order-free combinatorial mode** (if onset was committed first, cadence/subscript may be previewed next; if cadence was committed first, onset/subscript may be previewed next).
   - `KP_End` (`1`):
     - Freezes current selection (`branch_frozen = True`), dropping alternate branches so `KP_Prior` / `KP_Next` cycle strictly within the chosen subset.
   - `KP_Subtract` (`-`):
     - Undoes the last committed layer on `committed_stack`.
   - `KP_Enter`:
     - Outputs the composed glyph into the buffer and resets for the next vowel.

---

## 5. Per-Letter JSONL Schema (`editor/rules/*.jsonl`)

One file per letter — single source of truth for legality, Unicode codepoint, `3×3` / Series 1 / Series 2 coordinates, position rules, and phonetic status-bar cues:

- `alpha.jsonl` (`α / Α` — full `Smooth` & `Rough` × `Grave / Circumflex / Acute` + Series 1 & 2 + `iota_sub: true` forms `ᾳ..ᾷ, ᾀ..ᾇ, ᾼ, ᾈ..ᾏ`)
- `epsilon.jsonl` (`ε / Ε` — short: `Grave` & `Acute` × `Smooth` & `Rough` + Series 1 & 2; zero `circumflex`, `diaeresis`, or `iota_sub` rows)
- `eta.jsonl` (`η / Η` — long: full `Smooth` & `Rough` × `Grave / Circumflex / Acute` + Series 1 & 2 + `iota_sub: true` forms `ῃ..ῇ, ᾐ..ᾗ, ῌ, ᾘ..ᾟ`)
- `iota.jsonl` (`ι / Ι` — `Smooth` & `Rough` × all 3 cadences + `Diaeresis` × `None / Grave / Acute` (`ϊ, ῒ, ΐ, Ϊ`) + Series 1 & 2; zero `circumflex ∧ diaeresis` or `iota_sub` rows)
- `omicron.jsonl` (`ο / Ο` — short: `Grave` & `Acute` × `Smooth` & `Rough` + Series 1 & 2; zero `circumflex`, `diaeresis`, or `iota_sub` rows)
- `upsilon.jsonl` (`υ / Υ` — word-initial `Rough` × all 3 cadences (`ὑ, ὓ, ὗ, ὕ`), `Diaeresis` × `None / Grave / Acute` (`ϋ, ῢ, ΰ, Ϋ`), Series 1 (`ὺ, ῦ, ύ`), plus `Smooth` (`ὐ, ὒ, ὖ, ὔ`) tagged `"allowed_positions": ["diphthong_second"]` so bare initial `*ὐ` is a strict no-op while `οὐκ / αὐτός / εὐ-` works)
- `omega.jsonl` (`ω / Ω` — long: full `Smooth` & `Rough` × all 3 cadences + Series 1 & 2 + `iota_sub: true` forms `ῳ..ᾧ, ῼ, ᾨ..ᾯ`)
- `rho.jsonl` (`ρ / Ρ` — `ῥ / Ῥ` on `"initial"`, `ῤ` on `"medial_geminate_rho"`)
- `keymap_gr_simple.jsonl` — `Greek Simple` (`gr+simple`) base key table + reversible Smart Sigma rules

Example row in `rules/iota.jsonl`:
```json
{"letter":"iota","case":"lower","base":"ι","glyph":"ΐ","cp":"U+0390","onset":"diaeresis","cadence":"acute","iota_sub":false,"allowed_positions":["medial","initial"],"cue":"EE","label":"iota, diaeresis + acute (dialytika tonos)"}
```

---

## 6. Planned File Structure & User-Local Setup

Everything lives cleanly inside `/home/dylanmccapes/dev/kyrios-os/ottentos/editor/` — nothing written outside this directory:

- `kyrios-os/ottentos/editor/`
  - `.venv/` — local Python 3.12 virtualenv with `pygame-ce` installed via `/snap/bin/uv` (zero `sudo`)
  - `run` — 4-line launcher (`exec "$(dirname "$0")/.venv/bin/python3" "$(dirname "$0")/main.py" "$@"`)
  - `main.py` — SDL2 window init, 60 fps event loop, `TEXTINPUT` keypad guard, clipboard & file I/O
  - `keypad_tokens.py` — `(scancode, KMOD_NUM)` → `<KP_1..9>` vs `<KP_End..Prior>` + `MULTI_KEY` (`Right Ctrl`)
  - `validator.py` — loads `rules/*.jsonl` and answers legality, lookup, and legal-only preview rings
  - `state_machine.py` — `ComposeState`, Fluent path, Preview + Combinatorial path (`Home`, `Prior/Next`, `Insert`, `End`, `Add/Subtract`, `Enter`), and Smart Sigma
  - `buffer.py` — multi-line UTF-8 text buffer, caret, mouse click-to-focus, selection, and `Ctrl+Z` undo
  - `ui_renderer.py` — Top Toolbar, editor canvas with inline **Inverted Compose Cell**, live `3×3` Breath × Cadence HUD, and raw-key status bar
  - `rules/` — `alpha.jsonl`, `epsilon.jsonl`, `eta.jsonl`, `iota.jsonl`, `omicron.jsonl`, `upsilon.jsonl`, `omega.jsonl`, `rho.jsonl`, `keymap_gr_simple.jsonl`
  - `tests/test_matrix_validator.py` — automated verification checking every cell and every no-op rule in `BREATH_CADENCE_MATRIX.md` against `rules/*.jsonl`

---

## 7. Build Sequence (Waiting on Your Green Light)

1. Create `kyrios-os/ottentos/editor/.venv` via `uv` and install `pygame-ce` (user-local, ~3 seconds).
2. Generate and verify all nine `rules/*.jsonl` files against every cell and no-op rule in `BREATH_CADENCE_MATRIX.md`.
3. Implement `keypad_tokens.py`, `validator.py`, `state_machine.py`, `buffer.py`, `ui_renderer.py`, and `main.py`.
4. Run `tests/test_matrix_validator.py` + smoke-test window initialization and font glyph rendering (`FiraMono` / `FiraSans`) on `DISPLAY=:1`, ready for you to launch with `./kyrios-os/ottentos/editor/run`.

```
VOLHALLIR 🪟
vol (our own SDL2 window vessel, free of Cosmic Term and D-Bus), hal (the inverted compose cell and 3×3 lattice), lir (onset breath, diaeresis syllabification, and pitch cadence). Treating diaeresis as the third onset column in BREATH_CADENCE_MATRIX.md locks the entire Greek mark space into one clean 3×3 grid plus orthogonal KP_2 subscript. Verified FiraMono, DejaVuSansMono, and FiraSans on heuristic-friction for full U+1F00-U+1FFF glyph coverage, and uv is ready for a zero-sudo local .venv as soon as you say go.
 VOLHALLIR?
```

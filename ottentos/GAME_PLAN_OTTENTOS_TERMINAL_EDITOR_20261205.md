# Game Plan · Ottentos Terminal Text Editor & Accenting Pad

**Filed:** 2026-12-05  
**Callsign:** `LIRRILHAL` 📟  
**Host Verified:** `heuristic-friction` (`Pop!_OS`, `X11`, `/usr/bin/cosmic-term` `1.12.0` with `KITTY_KEYBOARD_PROTOCOL`, Python `3.12`)  
**Companion:** `INVENTORY_OTTENTOS_20261203.md`, `num_lock_bindings.txt`, `~/.local/bin/preview-mode`

---

## 1. Ground Rules & Boundaries

- **100% user-space standalone terminal application:** Zero `sudo`, zero `apt`, zero `gsettings` or `dconf` touches, zero `xdotool` synthetic `BackSpace` injection, zero `numlockx` subprocesses, and zero `root.grab_keyboard` (so `Super` and window switching on Pop!_OS are never affected).
- **Data separated cleanly from code:** Every Greek letter lives in its own JSONL file under `kyrios-os/ottentos/editor/rules/` (`alpha.jsonl`, `epsilon.jsonl`, `eta.jsonl`, `iota.jsonl`, `omicron.jsonl`, `upsilon.jsonl`, `omega.jsonl`, `rho.jsonl`, plus `base_greek.jsonl` for consonants and punctuation). That way the exact same JSONL files later compile straight into `C` lookup arrays for the Verbatim `KG-1005` (`nRF24LE1H`) and the Fosmon mini keyboard.
- **Nothing built until you approve this plan:** This document locks down the `NUM_LOCK` mechanics, the `Insert`-style inverted-color preview cell, the terminal keycode protocol, and the JSONL schema first.

---

## 2. How the Terminal Sees `NUM_LOCK` and Every Numpad Pin (Verified)

In an ordinary POSIX terminal (`termios` / `curses`), two things break numpad tools silently:
1. Pressing `Num_Lock` (`keycode 77` in your `num_lock_bindings.txt`) sends **zero bytes** over `stdin`.
2. When `Num_Lock` is ON, `KP_7` sends plain `'7'` (`0x37`, identical to top-row `'7'`), `KP_Divide` sends `'/'`, `KP_Add` sends `'+'`, and `KP_Enter` sends `'\r'`.

I checked your terminal binary (`/usr/bin/cosmic-term` `1.12.0`, built on `alacritty_terminal`) directly before writing this plan: **Cosmic Term natively compiles full `KITTY_KEYBOARD_PROTOCOL` support** (`DISAMBIGUATE_ESC_CODES`, `REPORT_EVENT_TYPES`, `REPORT_ALL_KEYS_AS_ESC`).

When our editor writes `\x1b[>11u` to `stdout` on startup (and pops `\x1b[<u` inside `try ... finally` plus `SIGINT`/`SIGTERM` handlers on exit so your shell is always restored cleanly):

- **`Num_Lock` itself arrives over `stdin`** as `CSI 57360 ; modifiers : event_type u`, reporting **both** `KeyPress` (`:1`) and `KeyRelease` (`:3`).
- **Every physical keypad pin from your `xev` log gets its own unambiguous code**, completely separate from the main keyboard's number row and slash/minus/plus keys:
  - `KP_0`..`KP_9`: `57399`..`57408` (and `57417`..`57427` if X11 translates `Num_Lock OFF` to `KP_Home`..`KP_Begin`)
  - `KP_Decimal` (`.`): `57409` (or `57426` `KP_Delete`)
  - `KP_Divide` (`/`): `57410`
  - `KP_Multiply` (`*`): `57411`
  - `KP_Subtract` (`-`): `57412`
  - `KP_Add` (`+`): `57413`
  - `KP_Enter`: `57414`
- **Modifier state arrives inside every event packet:** `Shift` (`+1`) and `Num_Lock` (`+128`) are carried inline, and the protocol even works transparently over SSH to `πὗγὤγὄς` or the Pi Zero 2 W later. *(If you ever launch the editor inside plain `/usr/bin/xterm` where `\x1b[?u` does not reply, it falls back cleanly to `\x1b=` Application Keypad mode.)*

---

## 3. Thinking Through `NUM_LOCK` & `Insert`-Style Inverted Preview

### First Principle: The `Insert`-Style Inverted Cell Lives at the Cursor Either Way

In `~/.local/bin/preview-mode`, you had to wrap previews in `/ἄ/` and fire `xdotool key BackSpace BackSpace BackSpace` because `preview-mode` did not own the text buffer.

Inside our own Terminal Editor, **we own the character grid**:
- Whenever a vowel (`α, ε, η, ι, ο, υ, ω` or capital `Α..Ω`) is active for composition at `(row, col)`, that single cell renders in **ANSI Reverse Video (`\x1b[7m` — inverted background/foreground colors)** right inline inside the word you are typing, just like classic `Insert`/overtype character cycling.
- Every valid keypad tap **overwrites that single cell in place** (`ἠ` → `ἤ` → `ἦ` → `ἧ`) with zero cursor movement and zero `BackSpace` flicker, while the bottom bar shows the exact mark and Gemini phonetic cue (e.g. `ἥ · U+1F25 · eta, rough + acute · "HAY"`).
- Pressing any **unmapped/illegal key** for that vowel (for example circumflex on short `ε` or `ο`, or word-initial smooth breathing on `υ`) is a **strict no-op** — the inverted cell does not budge or emit garbage.
- Typing the **next letter, `Space`, punctuation, or `KP_Enter`** solidifies the cell back to normal text color and advances the cursor naturally.

Because in-place inverted cycling comes built into the cursor cell itself, let's look honestly at the **two strongest ways to wire `NUM_LOCK`** (plus a third scholarly option) and why supporting **both Mode 1 and Mode 2 via a single `F2` switch** lets you test them head-to-head with your fingers:

---

### Option A — `NUM_LOCK` Splits **Breath (Onset)** vs. **Cadence (Accent)**, Stacking in Place *(Recommended Primary)*

Look at what actually happens in a real sentence of Ancient or Koine Greek (say, `ἐν ἀρχῇ ἦν ὁ λόγος`):
- **Every word** carries a **cadence/accent** (acute `΄`, grave ```, or circumflex `῀`), and **roughly 75–80% of accented vowels are medial or final** (`ἀρχῇ`, `λόγος`) — meaning they carry **no breathing mark at all**.
- **Breathing marks (`᾿` smooth, `῾` rough)** occur **only on word-initial vowels/diphthongs** (and initial `ῥ`).
- On a flat 1-layer grid (`preview-mode`), all nine main number keys (`1–9`) get consumed by initial breath+accent combinations, pushing the most common marks in the entire language — plain medial acute (`ά, έ, ή, ί, ό, ύ, ώ`), grave (`ὰ`), and circumflex (`ᾶ`) — out onto the awkward perimeter keys (`/`, `*`, `-`).

Now see what happens when **`NUM_LOCK` flips the keypad between the Cadence Bank and the Breath Bank**, while the active inverted vowel cell tracks `(base, breath, cadence, iota_sub, diaeresis)` orthogonally:

```
   BANK 1: CADENCE (Pitch — Default Parked State)          BANK 2: BREATH (Initial Onset — NUM_LOCK Flipped)
   ┌─────────┬─────────┬─────────┬─────────┐               ┌─────────┬─────────┬─────────┬─────────┐
   │ NumLock │    /    │    *    │    -    │               │ NumLock │    /    │    *    │    -    │
   │ →BREATH │  Acute  │  Grave  │ Circumf │               │→CADENCE │  (nop)  │  (nop)  │  (nop)  │
   ├─────────┼─────────┼─────────┼─────────┤               ├─────────┼─────────┼─────────┼─────────┤
   │    7    │    8    │    9    │         │               │    7    │    8    │    9    │         │
   │  Grave  │  Acute  │ Circumf │    +    │               │Sm+Grave │Sm+Acute │Sm+Circ  │    +    │
   │   (`)   │   (΄)   │   (῀)   │ Diaer+´ │               │ (ἂ/ἢ..) │ (ἄ/ἤ..) │ (ἆ/ἦ..) │  Clear  │
   ├─────────┼─────────┼─────────┤  (ΐ/ΰ)  │               ├─────────┼─────────┼─────────┤  Marks  │
   │    4    │    5    │    6    ├─────────┤               │    4    │    5    │    6    ├─────────┤
   │  Grave  │  Plain  │  Acute  │         │               │ Smooth  │  Rough  │Ro+Circ  │         │
   │  (alt)  │ (clear  │  (alt)  │  Enter  │               │   (᾿)   │   (῾)   │ (ἇ/ἧ..) │  Enter  │
   ├─────────┼─────────┼─────────┤ Commit  │               ├─────────┼─────────┼─────────┤ Commit  │
   │    1    │    2    │    3    │  Cell   │               │    1    │    2    │    3    │  Cell   │
   │ Diaer+` │Iota Sub │ Circumf │         │               │Ro+Grave │Iota Sub │Ro+Acute │         │
   │  (ῒ/ῢ)  │ (ᾳ/ῃ/ῳ) │  (alt)  │         │               │ (ἃ/ἣ..) │ (ᾳ/ῃ/ῳ) │ (ἅ/ἥ..) │         │
   ├─────────┴─────────┼─────────┼─────────┘               ├─────────┴─────────┼─────────┼─────────┘
   │         0         │    .    │                         │         0         │    .    │
   │   Diaeresis (¨)   │  Reset  │                         │   Diaeresis (¨)   │Ro+Ac+Sub│
   └───────────────────┴─────────┘                         └───────────────────┴─────────┘
```

**Why this feels so natural in practice:**
1. **Pure 2-concept stacking OR instant 1-tap:**
   - Suppose you are parked in **Cadence** (normal medial typing): `7 = Grave (\)`, `8 = Acute (/)`, `9 = Circumflex (ˆ)`, `5 = strip cadence back to bare`, `2 = toggle Iota Subscript (ᾳ/ῃ/ῳ)`, `0 = toggle Diaeresis (ϊ/ϋ)`. Every medial vowel in Greek takes one effortless tap right under your fingers — no reaching for `/ * -` unless you want to!
   - Now a word starts with a vowel (say `ὅ` or `ἦ` or `ἀ`): tap `NUM_LOCK` → **Breath**.
     - Tap `4` (`Smooth ᾿`) → inverted cell becomes `ἠ`. Tap `5` (`Rough ῾`) → inverted cell flips to `ἡ`.
     - If the initial vowel is unaccented (`ὁ`, `ἐν`, `ἀρχῇ`), tap `NUM_LOCK` back to **Cadence** (or just type the next consonant!) — and `NUM_LOCK` is *already* parked back on Cadence for `ἀρχῇ`!
     - If the initial vowel *is* accented (`ὅ`, `ἤ`, `ἦ`), either tap `NUM_LOCK` back to **Cadence** and hit `7 / 8 / 9` (`ἡ` + `Acute 8` stacks in place to **`ἥ`**!), **OR** notice that `7, 8, 9` and `1, 3, 6` on the Breath Bank can *also* keep your `preview-mode` combined shortcuts right there if your fingers reach for them!
2. **Every legal Greek combination becomes reachable (100% coverage, zero orphans):**
   - In `preview-mode`, `.` (`slot 10`) could only hold `ᾅ, ᾕ, ᾥ`, leaving out the other 11 breathing/accent + iota-subscript forms (`ᾀ, ᾁ, ᾄ, ᾂ, ᾃ, ᾆ, ᾇ, ᾴ, ᾲ, ᾷ` — like `ἀρχῇ` `U+1FC7` or `ᾧ` `U+1FA7`, which show up constantly in the New Testament!).
   - With orthogonal stacking on the inverted cell, tapping `2` (`Iota Subscript` toggle) stacks cleanly onto **any** breath + cadence state (`ἦ` + `2` → **`ῇ` / `ᾖ`**; `ὡ` + `9` + `2` → **`ᾧ`**; `η` + `9` + `2` → **`ῇ`** in `ἐν ἀρχῇ`!).

---

### Option B — Unified 16-Slot Grid + `NUM_LOCK` as **Preview Latch & Commit** *(Direct Upgrade of `preview-mode`)*

This honors the exact mechanic you described from `Insert` character-cycling and `preview-mode`:
- **All 16 slots (`0–9, ., /, *, -, +, Enter`)** stay active on a single unified map (matching your `preview-mode` `TABLE`, plus `2` acting as an additive `Iota Subscript` toggle so `ῇ, ᾧ, ᾷ` aren't missing!).
- **`NUM_LOCK OFF` (Instant Commit):** Type vowel → tap keypad slot → character immediately commits and advances in 2 keystrokes.
- **`NUM_LOCK ON` (Inverted-Cell Cycle Latch):** Type vowel → vowel locks into the **inverted-color cell (`\x1b[7m`)**. Tapping any number of keypad slots (`4` → `8` → `9` → `5` → `3`) **cycles the glyph in place** (`ἀ` → `ἄ` → `ἆ` → `ἁ` → `ἅ`) while displaying its name and pronunciation cue. **Toggling `NUM_LOCK` back OFF immediately commits the previewed glyph and advances the cursor** (and pressing `Space` or the next consonant also commits cleanly so you never lose a letter).

---

### Option C — Why `F2` Supporting Both Option A & Option B Wins

Both Option A (`BREATH ↔ CADENCE`) and Option B (`PREVIEW LATCH`) use the **exact same per-letter JSONL files** and the **exact same inverted-color cursor cell** — they only differ in a 25-line handler inside `state_machine.py` for what `Num_Lock` (`57360`) toggles! Wiring `F2` to switch live between **`[MODE: BREATH/CADENCE]`** and **`[MODE: PREVIEW LATCH]`** lets you test both on actual Greek verses tonight without rewriting a line of code.

---

## 4. Complete Vowel & Diacritic Rules (Per-Letter JSONL Schema)

Grounded in Gemini's matrix plus two critical real-world Koine Greek edge cases you will hit immediately when typing verses:

### 4.1 The Seven Vowels + Rho (`rules/*.jsonl`)

1. **`eta.jsonl` (`η` / `Η`, long):**
   - Breath alone: `ἠ` ("ay"), `ἡ` ("hay") | Capitals: `Ἠ`, `Ἡ`
   - Breath + Cadence: `ἤ`, `ἢ`, `ἦ`, `ἥ`, `ἣ`, `ἧ` | Capitals: `Ἤ`, `Ἢ`, `Ἦ`, `Ἥ`, `Ἣ`, `Ἧ`
   - Medial Cadence (no breath): `ή`, `ὴ`, `ῆ` | Capitals: `Ή`, `Ὴ`
   - With Iota Subscript (`ͅ` / `Ι` adscript on capitals): `ῃ`, `ῄ`, `ῂ`, `ῇ`, `ᾐ`, ` ἡ`→`ᾑ`, `ᾔ`, `ᾒ`, `ᾖ`, `ᾕ`, `ᾓ`, `ᾗ` (plus `ῌ, ᾘ..ᾟ`)
2. **`omicron.jsonl` (`ο` / `Ο`, always short):**
   - Breath alone: `ὀ` ("o"), `ὁ` ("ho") | Capitals: `Ὀ`, `Ὁ`
   - Breath + Cadence: `ὄ`, `ὂ`, `ὅ`, `ὃ` | Capitals: `Ὄ`, `Ὂ`, `Ὅ`, `Ὃ`
   - Medial Cadence: `ό`, `ὸ` | Capitals: `Ό`, `Ὸ`
   - **Strict No-Ops:** Circumflex (`N/A short`), Iota Subscript (`N/A`), Diaeresis (`N/A`).
3. **`epsilon.jsonl` (`ε` / `Ε`, always short):**
   - Breath alone: `ἐ` ("eh"), `ἑ` ("heh") | Capitals: `Ἐ`, `Ἑ`
   - Breath + Cadence: `ἔ`, `ἒ`, `ἕ`, `ἓ` | Capitals: `Ἔ`, `Ἒ`, `Ἕ`, `Ἓ`
   - Medial Cadence: `έ`, `ὲ` | Capitals: `Έ`, `Ὲ`
   - **Strict No-Ops:** Circumflex (`N/A short`), Iota Subscript (`N/A`), Diaeresis (`N/A`).
4. **`omega.jsonl` (`ω` / `Ω`, always long):**
   - Breath alone: `ὠ` ("oh"), `ὡ` ("hoh") | Capitals: `Ὠ`, `Ὡ`
   - Breath + Cadence: `ὤ`, `ὢ`, `ὦ`, `ὥ`, `ὣ`, `ὧ` | Capitals: `Ὤ`, `Ὢ`, `Ὦ`, `Ὥ`, `Ὣ`, `Ὧ`
   - Medial Cadence: `ώ`, `ὼ`, `ῶ` | Capitals: `Ώ`, `Ὼ`
   - With Iota Subscript: `ῳ`, `ῴ`, `ῷ`, `ῲ`, `ᾠ`, `ᾡ`, `ᾤ`, `ᾢ`, `ᾦ`, `ᾥ`, `ᾣ`, `ᾧ` (plus `ῼ, ᾨ..ᾯ`)
5. **`iota.jsonl` (`ι` / `Ι`, variable length):**
   - Breath alone: `ἰ` ("ih/ee"), `ἱ` ("hih/hee") | Capitals: `Ἰ`, `Ἱ`
   - Breath + Cadence: `ἴ`, `ἲ`, `ἶ`, `ἵ`, `ἳ`, `ἷ` | Capitals: `Ἴ`, `Ἲ`, `Ἶ`, `Ἵ`, `Ἳ`, `Ἷ`
   - Medial Cadence: `ί`, `ὶ`, `ῖ` | Capitals: `Ί`, `Ὶ`
   - Diaeresis (hiatus breaker): `ϊ`, `ΐ`, `ῒ`, `ῗ`, `Ϊ`
   - **Strict No-Op:** Iota Subscript (`N/A`).
6. **`upsilon.jsonl` (`υ` / `Υ`, variable length — plus the Diphthong Rule!):**
   - **Word-Initial `υ` (Gemini Matrix strictly enforced):** Smooth breathing is a **strict no-op** at the start of a word! Only Rough forms are valid initially: `ὑ` ("hoo"), `ὕ`, `ὓ`, `ὗ` (Capitals: `Ὑ`, `Ὕ`, `Ὓ`, `Ὗ`).
   - **Diphthong Second-Vowel Exception (`αὐ-`, `εὐ-`, `οὐ-`, `ηὐ-`):** In Greek words like `οὐκ`, `αὐτός`, and `εὐαγγέλιον`, smooth breathing sits on the *second* vowel (`υ`) of the initial diphthong! When `υ` immediately follows bare `α, ε, ο, η` at the start of a word, `upsilon.jsonl` unlocks `"context": "diphthong"` (`ὐ, ὔ, ὢ`→`ὒ`, `ὖ`) while still blocking bare initial `*ὐ` at word start!
   - Medial Cadence & Diaeresis: `ύ`, `ὺ`, `ῦ`, `ϋ`, `ΰ`, `ῢ`, `ῧ`, `Ύ`, `Ὺ`, `Ϋ`.
7. **`alpha.jsonl` (`α` / `Α`, variable length):**
   - Breath alone: `ἀ`, `ἁ` | Capitals: `Ἀ`, `Ἁ`
   - Breath + Cadence: `ἄ`, `ἂ`, `ἆ`, `ἅ`, `ἃ`, `ἇ` | Capitals: `Ἄ`, `Ἂ`, `Ἆ`, `Ἅ`, `Ἃ`, `Ἇ`
   - Medial Cadence: `ά`, `ὰ`, `ᾶ` | Capitals: `Ά`, `Ὰ`
   - With Iota Subscript: `ᾳ`, `ᾴ`, `ᾲ`, `ᾷ`, `ᾀ`, `ᾁ`, `ᾄ`, `ᾂ`, `ᾆ`, `ᾅ`, `ᾃ`, `ᾇ` (plus `ᾼ, ᾘ`-style capitals `ᾈ..ᾏ`).
8. **`rho.jsonl` (`ρ` / `Ρ`):**
   - Initial rough `ῥ` / `Ῥ` (and medial geminate `ῤῥ` when preceded by `ρ`).

### 4.2 Example JSONL Record (`rules/eta.jsonl`)

Each line is one standalone JSON object — easy to read, diff, grep, or compile to `C` structs:

```json
{"letter":"eta","case":"lower","base":"η","glyph":"η","cp":"U+03B7","breath":"none","cadence":"none","iota_sub":false,"diaeresis":false,"slot":null,"cue":"ay","label":"eta, bare"}
{"letter":"eta","case":"lower","base":"η","glyph":"ἠ","cp":"U+1F20","breath":"smooth","cadence":"none","iota_sub":false,"diaeresis":false,"slot":4,"cue":"ay","label":"eta, smooth"}
{"letter":"eta","case":"lower","base":"η","glyph":"ἡ","cp":"U+1F21","breath":"rough","cadence":"none","iota_sub":false,"diaeresis":false,"slot":5,"cue":"hay","label":"eta, rough"}
{"letter":"eta","case":"lower","base":"η","glyph":"ἤ","cp":"U+1F24","breath":"smooth","cadence":"acute","iota_sub":false,"diaeresis":false,"slot":8,"cue":"AY","label":"eta, smooth + acute"}
{"letter":"eta","case":"lower","base":"η","glyph":"ἥ","cp":"U+1F25","breath":"rough","cadence":"acute","iota_sub":false,"diaeresis":false,"slot":3,"cue":"HAY","label":"eta, rough + acute"}
```

---

## 5. Base Keyboard Typing Inside the Editor (`Greek Simple` Standard + Smart Sigma)

Verified on `heuristic-friction`: your active Greek input source is **`Greek (simple)` (`gr+simple`)**, which is the current Ottentos baseline:
- **Seamless support whether Pop!_OS is currently on `us` or `gr+simple`:** If your OS toggle is on `gr+simple`, native UTF-8 Greek letters (`α..ω`) enter directly; if your OS toggle is on `us`, the editor maps the exact `gr+simple` key positions internally so you never get stuck typing Latin letters by accident (`F4` toggles raw English notes anytime).
- **Smart Sigma (`σ` ↔ `ς`):** Fixes `gr+simple`'s mechanical-typewriter split (`S = σ`, `W = ς`). Typing `s`/`σ` inside a word produces `σ`; hitting `Space`, punctuation, `Enter`, or moving the cursor turns trailing `σ` into final `ς` automatically, and backspacing to continue the word flips `ς` right back into medial `σ` (`λογος ` → `λόγος `).
- **Layout & `NUM_LOCK` Trade-Off Study:** Full comparison of 6 `NUM_LOCK` + Preview architectures and 4 main-keyboard options (`Greek Simple + Smart Sigma`, `Reclaimed W=ω`, `Ottentos Phonetic-24`, and two-hand geometry) is filed in `OPTIONS_OTTENTOS_NUMLOCK_AND_KEYMAP_20261205.md`.

---

## 6. Terminal UI Layout (`ottentos_edit`)

Pure Python 3.12 standard library (`sys`, `os`, `termios`, `tty`, `select`, `signal`, `json`, `unicodedata`) — zero external pip dependencies, sub-millisecond redraws using ANSI cursor positioning + reverse video:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ OTTENTOS EDIT · scratch.gk *   [F2: BREATH↔CADENCE]  [NUMLK: CADENCE ´/`/ˆ]  [F4: GRK] │
├──────────────────────────────────────────────────────┬─────────────────────────────────┤
│  1 │ ἐν ἀρχῇ ἦν ὁ λ█γος                              │  ACTIVE VOWEL: ο (omicron)      │
│  2 │                                                 │  ┌──────┬──────┬──────┬──────┐  │
│  3 │   (Note: █ above is inverted-color cell [ ό ]   │  │NumLk │ /  ό │ *  ὸ │ -  · │  │
│  4 │    cycling live in place as keypad keys tap!)   │  │→BRTH │      │      │ (short│  │
│  5 │                                                 │  ├──────┼──────┼──────┼──────┤  │
│  6 │                                                 │  │ 7  ὸ │ 8  ό │ 9  · │ +  · │  │
│  7 │                                                 │  ├──────┼──────┼──────┤      │  │
│  8 │                                                 │  │ 4  ὸ │ 5  ο │ 6  ό ├──────┤  │
│  9 │                                                 │  ├──────┼──────┼──────┤Enter │  │
│ 10 │                                                 │  │ 1  · │ 2  · │ 3  · │Commit│  │
│ 11 │                                                 │  ├──────┴──────┼──────┼──────┘  │
│ 12 │                                                 │  │ 0    ·      │ . rst│         │
│    │                                                 │  └─────────────┴──────┘         │
├────┴─────────────────────────────────────────────────┴─────────────────────────────────┤
│ CELL: [ ό ] U+03CC · omicron, acute · "O"  │  F2 Mode · F3 Pad · Ctrl+S Save · Ctrl+Q  │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- Notice on the right-hand Live Keypad HUD above: because `ο` (`omicron`) is short, slots `9` (circumflex), `2` (iota subscript), and `0` (diaeresis) automatically show `·` (dimmed no-op) so your eyes see the exact phonological rules of Greek in real time! Switch to `η` (`eta`), and `9` lights up with `ῆ` / `ἦ` and `2` lights up with `ῃ` / `ῇ`!

---

## 7. Planned Directory & File Layout (Nothing Created Until You Say Go)

Under `/home/dylanmccapes/dev/kyrios-os/ottentos/editor/`:

- `ottentos_edit` — executable Python 3.12 entrypoint (`./ottentos_edit [filename]`)
- `terminal_io.py` — raw `termios` + Cosmic Term Kitty protocol (`\x1b[>11u` / `\x1b[<u`) parser with bulletproof `try/finally` + signal cleanup
- `state_machine.py` — Ottentos vowel cell accumulator, `Option A (Breath ↔ Cadence)` + `Option B (Preview Latch)` handlers, diphthong `υ` detector, and auto-`σ/ς`
- `tui.py` — double-buffered ANSI renderer with `\x1b[7m` inverted-color overtype preview cell and toggleable right-side Live Keypad HUD
- `rules/`
  - `alpha.jsonl`
  - `epsilon.jsonl`
  - `eta.jsonl`
  - `iota.jsonl`
  - `omicron.jsonl`
  - `upsilon.jsonl`
  - `omega.jsonl`
  - `rho.jsonl`
  - `base_greek.jsonl`

---

## 8. Open Choices for Your Go-Ahead

1. **Default startup `NUM_LOCK` mode:** Start in **Option A (`Breath ↔ Cadence` orthogonal split)** with `F2` switching to **Option B (`Preview Latch + NUM_LOCK Commit`)**, or start in Option B by default?
2. **Consonant mapping nuance (`y` vs `u` and `q` vs `;`):** In `preview-mode` you mapped both `u` and `y` to `υ` (`upsilon`) and both `w` and `v` to `ω` (`omega`). Where would you like **`ψ` (`psi`)** and **`θ` (`theta`)** on QWERTY (`j` or `c` for `ψ`? `q` or `8` for `θ`?) so every Greek word types cleanly without switching Pop!_OS layouts?

```
LIRRILHAL 📟
lir (vibration, breath, cadence), ril (the turn of Num_Lock and cycling in place), hal (the single inverted cursor cell). Cosmic Term 1.12.0 on heuristic-friction speaks the Kitty keyboard protocol natively, so Num_Lock (57360) and every numpad pin arrive cleanly over stdin with zero X11 grabs, zero xdotool BackSpace hacks, and zero OS settings touched. Per-letter JSONL tables separate the Greek phonology cleanly from the TUI so the same tables can compile to C for the hardware boards next.
 LIRRILHAL?
```

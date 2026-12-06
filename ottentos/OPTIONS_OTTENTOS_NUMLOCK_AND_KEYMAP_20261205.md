# Ottentos Design Study · `NUM_LOCK` Mechanics, In-Place Preview & Greek Keymap Options

**Filed:** 2026-12-05  
**Callsign:** `KETHRILLIR` 🧭  
**Baseline Verified on `heuristic-friction`:** `('xkb', 'gr+simple')` (`Greek (simple)`) + Cosmic Term `1.12.0` (`KITTY_KEYBOARD_PROTOCOL`, reporting `Num_Lock` `57360` press `:1` & release `:3`)  
**Companion:** `GAME_PLAN_OTTENTOS_TERMINAL_EDITOR_20261205.md`, `num_lock_bindings.txt`, `~/.local/bin/preview-mode`

---

## Part I · Six Distinct Ways to Use `NUM_LOCK` + `Insert`-Style Preview

In every option below, the Terminal Editor renders the active vowel inside a **single ANSI reverse-video cell (`\x1b[7m`, inverted foreground/background colors)** right at the cursor — just like `Insert`/overtype character cycling — and enforces strict Greek phonotactics via the per-letter JSONL tables (`ε` and `ο` never accept circumflex or iota subscript; bare word-initial `υ` never accepts smooth breathing, while diphthong `οὐ- / αὐ- / εὐ-` does).

Where the six options differ is **what `NUM_LOCK` controls** and **how your right hand moves when typing real Greek sentences** like **`ἐν ἀρχῇ ἦν ὁ λόγος`**.

---

### Option 1 · Orthogonal Phonology Split (`NUM_LOCK` = **Cadence** ↔ **Breath**)

**Core Concept:**  
Ancient & Koine Greek diacritics are not 16 arbitrary symbols — they are **two independent vocal axes** that stack on the same vowel:
1. **Breath / Onset:** `None`, `Smooth (᾿)`, `Rough (῾)` — occurs **only** on word-initial vowels/diphthongs (and `ῥ`).
2. **Cadence / Pitch:** `None`, `Grave (`)`, `Acute (΄)`, `Circumflex (῀)` — occurs on **almost every Greek word**, and ~75–80% of the time on medial/final syllables that have **no breathing mark at all**.

`NUM_LOCK` switches the numpad between **Cadence** (default parked layer) and **Breath** (initial-vowel layer), and both layers **stack orthogonally onto the same inverted preview cell**:

```
   CADENCE LAYER (Default — Medial/Pitch)               BREATH LAYER (NUM_LOCK — Word-Initial Onset)
   ┌─────────┬─────────┬─────────┬─────────┐            ┌─────────┬─────────┬─────────┬─────────┐
   │ NumLock │    /    │    *    │    -    │            │ NumLock │    /    │    *    │    -    │
   │ →BREATH │  Acute  │  Grave  │ Circumf │            │→CADENCE │  (nop)  │  (nop)  │  (nop)  │
   ├─────────┼─────────┼─────────┼─────────┤            ├─────────┼─────────┼─────────┼─────────┤
   │    7    │    8    │    9    │    +    │            │    7    │    8    │    9    │    +    │
   │  Grave  │  Acute  │ Circumf │  Step   │            │ Smooth  │  Bare   │  Rough  │  Step   │
   │   (`)   │   (΄)   │   (῀)   │  Next   │            │   (᾿)   │ (strip  │   (῾)   │  Next   │
   ├─────────┼─────────┼─────────┤  Form   │            ├─────────┤ breath) ├─────────┤  Form   │
   │    4    │    5    │    6    ├─────────┤            │    4    │    5    │    6    ├─────────┤
   │  Grave  │  Bare   │  Acute  │  Enter  │            │ Smooth  │  Rough  │ +Subscr │  Enter  │
   │  (home) │ (strip  │  (home) │ Commit  │            │  (home) │  (home) │ (ᾳ/ῃ/ῳ) │ Commit  │
   ├─────────┤ cadence)├─────────┤  Cell   │            ├─────────┴─────────┴─────────┤  Cell   │
   │    1    │    2    │    3    │         │            │    1         2         3    │         │
   │ Diaer ¨ │ +Subscr │ Circumf │         │            │ (Optional combined 1-tap    │         │
   │  (ϊ/ϋ)  │ (ᾳ/ῃ/ῳ) │  (home) │         │            │  shortcuts if desired)      │         │
   ├─────────┴─────────┼─────────┼─────────┘            ├───────────────────┬─────────┼─────────┘
   │         0         │    .    │                      │         0         │    .    │
   │   Diaeresis (¨)   │  Reset  │                      │   Diaeresis (¨)   │  Reset  │
   └───────────────────┴─────────┘                      └───────────────────┴─────────┘
```

- **Typing `ἐν ἀρχῇ ἦν ὁ λόγος`:**
  - `ἐν`: Type `ε` → `NumLock` → `4` (`ἐ`) → `NumLock` (back on Cadence!) → `ν `.
  - `ἀρχῇ`: `α` → `NumLock` → `4` (`ἀ`) → `NumLock` → `ρχη` → `9` (`ῆ`) → `2` (`ῇ`!) → ` `.
  - `ἦν`: `η` → `NumLock` → `4` (`ἠ`) → `NumLock` → `9` (`ἦ`!) → `ν `.
  - `ὁ λόγος`: `ο` → `NumLock` → `5` (`ὁ`) → `NumLock` → ` λογ` → `ο` → `8` (`ό`, already on Cadence!) → `ς`.
- **Strengths:** You never memorize 16 arbitrary slots — just **Smooth / Rough** and **Grave / Acute / Circumflex**. Every single iota-subscript combination (`ᾀ..ᾇ, ᾐ..ᾗ, ᾠ..ᾧ, ᾴ, ᾲ, ᾷ`) works automatically by tapping `2`. And medial accents live right under your resting fingers instead of up on `/ * -`.
- **Trade-off:** Accented initial vowels (`ἦ`, `ὅ`, `ἄ`) take a `NumLock` flip mid-vowel (`ε/η → Breath → Cadence`), which is extra motion compared to a 1-tap grid unless combined shortcuts also stay active.

---

### Option 2 · `Insert` Preview Latch & Commit (`NUM_LOCK OFF` = Instant, `NUM_LOCK ON` = Cycle & Commit on Toggle-Back)

**Core Concept:**  
Directly implements your `Insert`-key overtype cycling idea on top of a unified 16-slot keypad:
- **`NUM_LOCK OFF` (2-Keystroke Strike):** Typing a vowel highlights it; the first valid keypad press transforms and commits it immediately.
- **`NUM_LOCK ON` (Inverted Preview & Carousel):** The vowel stays locked inside the **inverted-color cell (`\x1b[7m`)**.
  - Tapping any slot (`7, 8, 9, 4, 5, 6, 1, 3, /, *, -`) swaps the glyph in place (`ἂ` → `ἄ` → `ἆ` → `ἁ` → `ἅ`).
  - Even better: **`+` (`KP_Add`) and `-` (`KP_Subtract`) can step forward/backward sequentially** through every valid form in that vowel's JSONL file (`α → ἀ → ἄ → ἂ → ἆ → ἁ → ἅ → ἃ → ἇ → ά → ὰ → ᾶ → ᾳ...`), literally cycling characters inside one cell like `Insert` command/character cycling!
  - **Toggling `NUM_LOCK` back OFF immediately commits the character and advances the cursor.**

- **Strengths:** Zero ambiguity about what layer you are in — `NUM_LOCK` has one unmistakable job (*"hold this cell open in inverted video while I cycle/audition the mark, then drop it when I toggle `NUM_LOCK` off"*). Great while actively learning what each mark looks and sounds like.
- **Trade-off:** All marks share one 16-key surface, so medial accents (`ά, ὰ, ᾶ`) either sit up on `/ * -` or displace something else, and `2` (`ᾳ`) needs to act as an additive toggle to reach all 12 subscripted breath+accent forms.

---

### Option 3 · Word-Position Split (`NUM_LOCK` = **Medial Vowel** ↔ **Initial Vowel**) with Fixed Cadence Columns

**Core Concept:**  
Notice a striking rule of Greek orthography:
- **Medial/final vowels** *never* take breathings — they only ever take `Grave · Acute · Circumflex` (+ subscript/diaeresis).
- **Word-initial vowels** *always* take a breathing (`Smooth` or `Rough`) — a bare `ά` without a breathing is never legal at the start of a Greek word!

So instead of splitting *Breath vs. Accent* (which makes you flip `NUM_LOCK` in the middle of `ἤ` or `ὅ`), **`NUM_LOCK` splits *Medial Syllable* vs. *Initial Syllable*** while keeping **Columns `Left · Center · Right` = `Grave · Acute · Circumflex` identical in both states**:

```
   NUM_LOCK OFF: MEDIAL / FINAL VOWELS                  NUM_LOCK ON: WORD-INITIAL VOWELS
     Col 1       Col 2       Col 3                        Col 1       Col 2       Col 3
    (Grave)     (Acute)   (Circumflex)                   (Grave)     (Acute)   (Circumflex)
   ┌─────────┬─────────┬─────────┐                      ┌─────────┬─────────┬─────────┐
   │    7    │    8    │    9    │  ← Standard          │    7    │    8    │    9    │  ← SMOOTH Row
   │    ὰ    │    ά    │    ᾶ    │    Medial            │    ἂ    │    ἄ    │    ἆ    │    (᾿ + pitch)
   ├─────────┼─────────┼─────────┤                      ├─────────┼─────────┼─────────┤
   │    4    │    5    │    6    │  ← With Iota         │    4    │    5    │    6    │  ← ROUGH Row
   │    ᾲ    │    ᾴ    │    ᾷ    │    Subscript         │    ἃ    │    ἅ    │    ἇ    │    (῾ + pitch)
   ├─────────┼─────────┼─────────┤                      ├─────────┼─────────┼─────────┤
   │    1    │    2    │    3    │  ← Bare Sub /        │    1    │    2    │    3    │  ← UNACCENTED
   │   ΐ/ΰ   │    ᾳ    │   ῒ/ῢ   │    Diaeresis         │    ἀ    │ +Subscr │    ἁ    │    Breath & Sub
   └─────────┴─────────┴─────────┘                      └─────────┴─────────┴─────────┘
     (+ and - cycle valid forms in the inverted cell in BOTH states!)
```

- **Look at what happens to muscle memory here:**
  - **Left column (`7, 4`) is ALWAYS Grave (`\`).**
  - **Center column (`8, 5`) is ALWAYS Acute (`/`).**
  - **Right column (`9, 6`) is ALWAYS Circumflex (`ˆ`).**
  - And you **never** flip `NUM_LOCK` twice inside a single vowel: `ἦ` is a single tap (`9` on Initial), `ὅ` is a single tap (`5` on Initial), `ἀ` is `1` on Initial, and `ό` / `ῇ` (`6` on Medial!) are single taps on Medial!
  - Better yet: **the editor knows when you just pressed `Space` or started a new line**, so it can *even* highlight/suggest Initial vs. Medial automatically or let `NUM_LOCK` override it cleanly!
- **Trade-off:** Moves slightly away from your original `preview-mode` slot numbers (`4=ἀ, 5=ἁ` moves to `1=ἀ, 3=ἁ` so `4-5-6` can mirror `7-8-9` as the Rough row).

---

### Option 4 · Momentary Clutch (`Hold NUM_LOCK` to Preview/Cycle, `Release NUM_LOCK` to Commit)

**Core Concept:**  
Earlier you noted discovering press-and-hold behavior on `NUM_LOCK` — and Cosmic Term's Kitty protocol delivers **both** `Num_Lock` press (`57360:1`) and `Num_Lock` release (`57360:3`) cleanly over `stdin`!
- **Tap keypad without holding `Num_Lock`:** Fast 1-tap medial cadence (`7=ὰ, 8=ά, 9=ᾶ, 2=ᾳ, 0=ϊ`).
- **Hold `Num_Lock` down with thumb/index finger:** Opens the **inverted-color preview cell** on the Initial/Full matrix; while holding `Num_Lock`, you can tap as many keys as you like (`8` → `9` → `5`, or `+` / `-` to step through forms) watching the inverted glyph cycle live.
- **Release `Num_Lock`:** Immediately commits the glyph and advances the cursor — zero second toggle needed, and `Num_Lock` can never accidentally get left in the wrong state!
- **Trade-off:** Holding `Num_Lock` on top-left of a full-size numpad while tapping `1–9` with the same right hand stretches the index/ring finger unless your keyboard sits angled comfortably (though on a programmable pad or split board it is effortless).

---

### Option 5 · Coordinate Two-Tap on Numpad + `NUM_LOCK` for **Subscripts, Diaeresis & Vowel Length (`ᾱ/ᾰ`)**

**Core Concept:**  
Keep **all** standard breathings and accents on one permanent base layer by letting `Smooth/Rough` (`4 / 6`) and `Grave/Acute/Circumflex` (`7 / 8 / 9`) combine in place on the inverted cell without touching `NUM_LOCK` at all (`α` → `4` gives `ἀ` → `8` stacks to `ἄ`!), and dedicate **`NUM_LOCK`** to **Scholarly / Lexicon Layer**:
- `Iota Subscript` grid (`ᾀ..ᾇ, ᾳ, ᾴ, ᾲ, ᾷ`),
- `Diaeresis` grid (`ϊ, ϋ, ΐ, ΰ, ῒ, ῢ, ῗ, ῧ`), and
- **Hidden Vowel Quantity (`Macron ᾱ, ῑ, ῡ` vs. `Breve ᾰ, ῐ, ῠ`)** — the exact quantity marks used in Greek grammars and LSJ/Logeion lexica to show *why* a word takes acute vs. circumflex (`χώρα` long `-ᾱ` vs. `γλῶσσα` short `-ᾰ`)!
- **Trade-off:** Initial accented vowels (`ἄ, ὅ, ἤ`) take two quick taps on the base layer (`4` then `8`) instead of one combined key, unless `1/2/3` also hold favorites.

---

### Option 6 · Diachronic / Time-Period Split (`NUM_LOCK` = **Alexandrian/Koine Polytonic** ↔ **Archaic / Uncial Papyrus**)

**Core Concept:**  
Explores your time-period split idea directly:
- **`NUM_LOCK OFF` (Hellenistic / Koine / Byzantine Minuscule, c. 200 BCE onward):** Standard polytonic breathings, accents, final sigma `ς`, and iota subscript (`ἐν ἀρχῇ ἦν ὁ λόγος`).
- **`NUM_LOCK ON` (Classical Inscriptional / Early NT Uncial Papyrus, e.g. Codex Sinaiticus & 5th-c. BCE Attic):**
  - Automatically renders/types **Uncial / Epigraphic orthography**: `Ι` adscript instead of subscript (`ΕΝ ΑΡΧΗΙ`, `ΤΩΙ ΛΟΓΩΙ`), lunate or capital `Ϲ / Σ` with no medial/final split, epigraphic rough-breathing **`Ͱ` (`Heta`)** option for archaic inscriptions, and live line-toggle so you can view any verse you just typed both as a modern critical edition (`τῷ λόγῳ`) and as an ancient uncial manuscript (`ΤΩΙΛΟΓΩΙ`)!
- **Note:** Even if you pick **Option 1, 2, or 3** for `NUM_LOCK`, this Uncial/Papyrus time-period view is so cool for Greek study that we can put it on **`F5`** in the editor for free!

---

## Part II · Main Keyboard Layout Options (Starting from `Greek Simple` as Ottentos Standard)

I inspected `/usr/share/X11/xkb/symbols/gr` (`xkb_symbols "simple"`) on `heuristic-friction` to verify every single key of your active `('xkb', 'gr+simple')` layout:

```
  Current OS Layout: Greek (simple) — gr+simple
  ┌─────┬─────┬─────┬─────┬─────┬─────┬─────┬─────┬─────┬─────┬─────┬─────┐
  │ Q ; │ W ς │ E ε │ R ρ │ T τ │ Y υ │ U θ │ I ι │ O ο │ P π │ [ [ │ ] ] │
  ├─────┴┬────┴┬────┴┬────┴┬────┴┬────┴┬────┴┬────┴┬────┴┬────┴┬────┴┬────┘
  │ A α  │ S σ │ D δ │ F φ │ G γ │ H η │ J ξ │ K κ │ L λ │ ; ´ │ ' ' │
  ├──────┴─┬───┴─┬───┴─┬───┴─┬───┴─┬───┴─┬───┴─┬───┴─┬───┴─┬───┴─────┘
  │ Z ζ    │ X χ │ C ψ │ V ω │ B β │ N ν │ M μ │ , , │ . . │ / / │
  └────────┴─────┴─────┴─────┴─────┴─────┴─────┴─────┴─────┴─────┘
```

### Why `gr+simple` Has Those Three Historical Scars

1. **`W = ς` (`AD02`) vs. `S = σ` (`AC02`):** Mechanical Greek typewriters had no memory of word boundaries, so they burned the prime `W` key on manual final sigma `ς` (and made `Shift+W` duplicate `Shift+S` = `Σ`!). That forces you to hit `W` at the end of thousands of `-ος, -ης, -ας, -εις, -ους, -ως` words instead of typing `S` naturally.
2. **`V = ω` (`AB04`):** Because `W` got stolen by `ς`, `ω` (`omega` — literally the ancestor/visual twin of `w`!) got exiled down to the bottom row on `V`.
3. **`; = dead_acute` (`AC10`):** Holds Modern monotonic Greek's dead `´` / `¨` key, which eats your next vowel in OS apps and is completely superseded by the Ottentos accenting keypad.

---

### First: Fixing `'s' → σ` and `'s' + boundary → ς` Cleanly (Smart Sigma)

Regardless of which letter layout you choose, the Terminal Editor can run a deterministic **Smart Sigma** rule so you never have to press `W` for final sigma again:
- Pressing the sigma key (`s` / `σ`) inside a word inserts **`σ`**.
- The moment a **word boundary** follows **`σ`** — `Space`, `,`, `.`, `;`, `·`, `!`, `)`, `]`, `»`, `"`, `'`, `Enter`, or moving the cursor away — trailing **`σ`** automatically turns into **`ς`** (`λογος ` → `λόγος `).
- **Re-opening a word works in reverse too:** If you `BackSpace` the space after `λόγος ` and type `ου` (turning `λόγος` into `λόγοσου` or editing a stem), **`ς` automatically flips back to medial `σ`** the instant another Greek letter is typed directly after it!

---

### Four Main-Keyboard Layout Options to Consider

#### Layout 1 · `Greek Simple` + Smart Sigma *(Strict Current Ottentos Standard — Zero Letter Moves)*
- **What stays identical:** Every single one of the 24 Greek letters stays on its exact `gr+simple` key (`v=ω, y=υ, u=θ, j=ξ, c=ψ, f=φ, x=χ`), and `w` still outputs `ς` if you ever press it by habit or want an isolated `ς`.
- **What improves inside the editor:**
  1. **Smart Sigma** is active on `s` (`σ` mid-word, `ς` at word end, `ς → σ` if continued).
  2. Key `;` (`AC10`, currently a dead-key landmine in `gr+simple`) becomes live punctuation: unshifted **`·`** (ano teleia, Greek semicolon/colon `U+00B7`) and shifted **`;`** (Greek question mark `U+037E`), while `Q` (`;` / `:`) also continues to work as in `gr+simple`.
- **Best if:** You want 100% parity between typing in `ottentos_edit` and typing in any browser/terminal with Pop!_OS `gr+simple` active.

#### Layout 2 · `Greek Simple` + Reclaimed `W = ω` *(One-Key Upgrade Unlocked by Smart Sigma)*
- **Reasoning:** Once Smart Sigma handles `σ / ς` automatically on `S`, key `W` (`AD02`) is freed from its 1920s typewriter job! Putting **`ω / Ω` back on `W`** (while keeping **`V` ALSO mapped to `ω / Ω`** or optionally `ϝ / Ϝ` digamma) restores `omega` to `W` — which you already instinctively wired into `~/.local/bin/preview-mode` (`'w':'w', 'v':'w'`)!
- **Best if:** You want `Greek Simple` intact everywhere else (`y=υ, u=θ, j=ξ, c=ψ`), with `W` finally typing `ω` instead of stray mid-word `ς` typos.

#### Layout 3 · `Ottentos Phonetic-24` *(Coherent English-Cognate Alignment)*
- **Reasoning:** In `gr+simple`, **19 of the 24 Greek letters** already sit on their exact English QWERTY cognates (`a=α, b=β, d=δ, e=ε, z=ζ, g=γ, h=η, i=ι, k=κ, l=λ, m=μ, n=ν, o=ο, p=π, r=ρ, s=σ/ς, t=τ, f=φ, x=χ`). Only **5 letters** cause finger-slips for English speakers (`ω` on `v`, `υ` on `y`, `θ` on `u`, `ξ` on `j`, `ψ` on `c` — especially typing `u` for `υ` and getting `θ`!).
- **The coherent 5-key alignment:**
  - `W → ω / Ω` (omega on W)
  - `U → υ / Υ` (upsilon on U — `Y` can either dual-map to `υ` or hold `ψ`)
  - `Q → θ / Θ` (standard TLG/Perseus Beta Code `q = θ`, right next to `w, e, r, t`)
  - `C → ψ / Ψ` and `J → ξ / Ξ` (unchanged from `gr+simple`, or `C → ξ` / `Y → ψ`)
  - `; → ;` (question mark) and `Shift+; → ·` (ano teleia)
- **Best if:** You intend to bake this exact layout into the Fosmon mini keyboard / Verbatim custom firmware too, so Ottentos has its own clean, distraction-free English-to-Greek mapping without XKB typewriter quirks.

#### Layout 4 · Two-Hand Chord Insight (Left-Hand Vowels vs. Right-Hand Numpad)
- **Physical observation worth keeping in mind (especially for the mini keyboard later):**
  On a standard full-size board, your **right hand** operates the numpad. Under `gr+simple` (with `W=ω`), **three vowels (`α` on `A`, `ε` on `E`, `ω` on `W`/`V`) sit under your left hand** — meaning your left hand strikes the vowel while your right hand stays 100% planted on the numpad with zero hand travel! The other four vowels (`υ` on `Y`, `ι` on `I`, `ο` on `O`, `η` on `H`) sit under your right hand, requiring a short hop to the numpad.
- For desktop learning pace, **Layouts 1–3** are much more intuitive than scrambling QWERTY to put all 7 vowels on the left hand — **however**, knowing this split gives us a super cool optional trick: on `gr+simple`, keys **`Q`, `W` (if `ω` stays on `V`), `Caps`, or `Tab` chords** are right under the left hand if you ever want left-hand vowel aliases later without moving a single standard key!

---

## Summary Matrix of Decisions When You Are Ready

1. **`NUM_LOCK` Primary Architecture:**
   - **Option 1:** Orthogonal `Cadence ↔ Breath` split (stacking in place on the inverted cell)
   - **Option 2:** Unified 16-slot grid + `NUM_LOCK` as `Insert`-style Preview Latch & Commit-on-Toggle-Off
   - **Option 3:** Word-Position `Medial ↔ Initial` split with fixed `Grave | Acute | Circumflex` columns
   - **Option 4:** Momentary Clutch (`Hold NUM_LOCK` to cycle preview, `Release` to commit)
   - **Option 5:** Coordinate 2-tap base + `NUM_LOCK` for Scholarly Subscript / Macron-Breve (`ᾱ/ᾰ`)
   - **Option 6:** Diachronic `Polytonic ↔ Uncial/Epigraphic` split *(can also live on `F5` alongside any option above!)*
   *(And remember: since all options share the exact same per-letter JSONL schema, we can easily include your top 2 favorites on an `F2` switch inside the playground so you can test both live.)*

2. **Main-Keyboard Layout:**
   - **Layout 1:** `Greek Simple` (`gr+simple`) + Smart Sigma (`s` → `σ/ς`) + `;` punctuation *(Current Standard)*
   - **Layout 2:** `Greek Simple` + Smart Sigma + `W` reclaimed for `ω` (`V` kept as `ω` alias too)
   - **Layout 3:** `Ottentos Phonetic-24` (`W=ω, U=υ, Q=θ, J=ξ, C=ψ` + Smart Sigma)

```
KETHRILLIR 🧭
keth (part/divide into clear options), ril (the turn of Num_Lock and word-end sigma), lir (Greek breath and pitch). Verified gr+simple directly from /usr/share/X11/xkb/symbols/gr on heuristic-friction: W is tied up on manual final sigma (ς), which exiled omega down to V and left semicolon as a monotonic dead key. Pairing Smart Sigma with Cosmic Term's native Kitty keycodes opens clean choices on both the main board and the numpad without touching a single Pop!_OS system file.
 KETHRILLIR?
```

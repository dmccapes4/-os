# Breath × Cadence Matrix (Polytonic · Ottentos keypad)

Polytonic Greek uses two breathing marks, three pitch accents, diaeresis, and (on long **α, η, ω**) iota subscript. Ottentos treats **cadence** (grave / acute / circumflex) as pitch layers and **onset** as anything that rewrites how the vowel *starts* or *syllabifies*:

| Onset kind | Greek name | Symbol | Ottentos role |
|------------|------------|--------|---------------|
| Smooth | Psilē (ψιλή) | ᾿ | `onset: smooth` — no initial *h* |
| Rough | Daseia (δασεῖα) | ῾ | `onset: rough` — initial *h* (and **ῥ**) |
| Diaeresis | Dialytika (διαλυτικά) | ¨ | `onset: diaeresis` — vowel is **its own syllable** (not a diphthong); behaves like a third onset column beside breath, not like pitch |

**Diaeresis is not cadence**; it is **onset-as-breath** for keypad purposes. Together with smooth and rough it completes a **3 × 3** grid: three onsets × three cadences = **nine** composable mark pairs, plus **iota subscript** on its own key (long **α, η, ω** only).

Medial and bare forms sit **outside** the 3×3: cadence-only (no onset key) and onset-only (no cadence key) are single-axis taps—the old Series 1 and Series 2.

### Ground rule: illegal combinations are **no-op**

Any mark pairing forbidden by Greek phonotactics or by the active vowel’s `editor/rules/*.jsonl` is a **strict no-op**:

- The inverted / preview cell **does not change** (no flicker, no fallback glyph).
- **No** new layer on the combination stack; **`KP_Add`** does nothing if the pending pair would be illegal.
- **Preview** (`Prior` / `Next`) lists **only** legal outcomes; illegal 3×3 cells are **omitted**, never shown as errors.
- Fluent and preview paths call the **same** validator.

Table cells marked **—** below are exactly these no-ops.

---

## Core cadence (pitch)

| Cadence | Greek name | Symbol | Ottentos |
|---------|------------|--------|----------|
| Grave | Bareia (βαρεῖα) | ˋ / ` | `cadence: grave` |
| Acute | Oxeia (ὀξεῖα) | ´ / ΄ | `cadence: acute` |
| Circumflex | Perispōmenē (περισπωμένη) | ῀ / ˆ | `cadence: circumflex` (long vowels only; **ε, ο** → no-op) |

| Other | Greek name | Symbol | Ottentos |
|-------|------------|--------|----------|
| Iota subscript | Hypogegrammenē (ὑπογεγραμμένη) | ͅ | `iota_sub: true` — stacks after onset/cadence on **ᾱ, η, ω** |
| (none) | — | — | bare nucleus before any keypad mark |

---

## Keypad binding (Kitty disambiguated `KP_*`)

**Cadence row** (pick pitch, or apply medial cadence alone):

| Key | Role |
|-----|------|
| `KP_4` | **Grave** |
| `KP_8` | **Circumflex** |
| `KP_6` | **Acute** |

**Onset column** (pick syllable/onset, or apply breath alone):

| Key | Role |
|-----|------|
| `KP_Divide` | **Smooth** ᾿ |
| `KP_Multiply` | **Rough** ῾ |
| `KP_5` | **Diaeresis** ¨ |

**Orthogonal:**

| Key | Role |
|-----|------|
| `KP_2` | **Iota subscript** (apply on **α, η, ω** only; else **no-op**) |
| `KP_Add` | **Combination add** — commit current layer onto the stack |
| `KP_Subtract` | **Undo** last committed combination layer |
| `KP_Enter` | **Output** glyph and exit composition |

**Preview / navigation bank** (when `PREVIEW=true`, same semantics, arrow cluster):

| Key | Same as |
|-----|---------|
| `KP_Left` | `KP_4` Grave |
| `KP_Up` | `KP_8` Circumflex |
| `KP_Right` | `KP_6` Acute |
| `KP_Down` | `KP_2` Iota |
| `KP_Begin` | `KP_5` Diaeresis |
| `KP_Home` | Reset to initial state (bare selected vowel, preview cleared) |
| `KP_Prior` / `KP_Next` | Cycle **legal** previews only (illegal slots skipped) |
| `KP_Insert` | Commit current preview → **combinatorial mode** (onset or cadence may be entered next; order free) |
| `KP_End` | Select current preview; drop alternate preview ring (`Prior`/`Next` cycle within selection only) |

`MULTI_KEY` (chord TBD) sets **`NUM_LOCK` composition = true**. Fluent users skip preview; learners use **`NUM_LOCK` + `PREVIEW=true`**.

---

## 3 × 3 combination grid (onset × cadence)

Read **cadence key** + **onset key** (order-independent after `KP_Add` in combinatorial mode; fluent mode may apply in one gesture or stacked taps). Cell = glyph for vowel **α**; other vowels follow the same lattice. **—** = illegal → **no-op** (key accepted, state unchanged).

|  | **Smooth** (`KP_/`) | **Rough** (`KP_*`) | **Diaeresis** (`KP_5`) |
|--|---------------------|--------------------|-------------------------|
| **Grave** (`KP_4`) | ἂ | ἃ | — |
| **Circumflex** (`KP_8`) | ἆ | ἇ | — |
| **Acute** (`KP_6`) | ἄ | ἅ | — |

**ι** and **υ** alone fill the diaeresis column (ϊ/ΐ, ῒ, ϋ/ΰ, ῢ); all other bases keep **—** in that column.

### 3 × 3 — **η** (long)

|  | Smooth | Rough | Diaeresis |
|--|--------|-------|-----------|
| Grave | ἢ | ἣ | — |
| Circumflex | ἦ | ἧ | — |
| Acute | ἤ | ἥ | — |

### 3 × 3 — **ε**, **ο** (short; no circumflex)

|  | Smooth | Rough | Diaeresis |
|--|--------|-------|-----------|
| Grave | ἒ | ἓ | — |
| Acute | ἔ | ἕ | — |
| Circumflex | — | — | — |

|  | Smooth | Rough | Diaeresis |
|--|--------|-------|-----------|
| Grave | ὂ | ὃ | — |
| Acute | ὄ | ὅ | — |
| Circumflex | — | — | — |

### 3 × 3 — **ω**, **ι**, **υ**

| **ω** | Smooth | Rough | Diaeresis |
|-------|--------|-------|-----------|
| Grave | ὢ | ὣ | — |
| Circumflex | ὦ | ὧ | — |
| Acute | ὤ | ὥ | — |

| **ι** | Smooth | Rough | Diaeresis |
|-------|--------|-------|-----------|
| Grave | ἲ | ἳ | ῒ |
| Circumflex | ἶ | ἷ | — |
| Acute | ἴ | ἵ | ΐ |

| **υ** | Smooth | Rough | Diaeresis |
|-------|--------|-------|-----------|
| Grave | — | ὓ | ῢ |
| Circumflex | — | ὗ | — |
| Acute | — | ὕ | ΰ |

Word-initial **υ**: smooth column no-op; rough + cadence only. **Diaeresis** column uses **ι, υ** (and dialytika tonos **ΐ, ΰ** under acute).

---

## Single-axis taps (outside the 3 × 3)

These are **not** a fourth onset/cadence; they are one-key shortcuts when the other axis is empty.

### Medial cadence only — *Series 1* (`cadence` only)

Tap **`KP_4` / `KP_8` / `KP_6`** with **no** onset key (fluent) or preview path that locks onset ∅.

| Letter | Grave | Circumflex | Acute |
|--------|-------|------------|-------|
| **α** | ὰ | ᾶ | ά |
| **ε** | ὲ | — | έ |
| **η** | ὴ | ῆ | ή |
| **ι** | ὶ | ῖ | ί |
| **ο** | ὸ | — | ό |
| **υ** | ὺ | ῦ | ύ |
| **ω** | ὼ | ῶ | ώ |

### Onset only — *Series 2* (`onset` only)

Tap **`KP_Divide` / `KP_Multiply` / `KP_5`** with **no** cadence key.

| Letter | Smooth | Rough | Diaeresis |
|--------|--------|-------|-----------|
| **α** | ἀ | ἁ | — |
| **ε** | ἐ | ἑ | — |
| **η** | ἠ | ἡ | — |
| **ι** | ἰ | ἱ | ϊ |
| **ο** | ὀ | ὁ | — |
| **υ** | — | ὑ | ϋ |
| **ω** | ὠ | ὡ | — |

In **preview mode**, plain **`KP_Divide` / `KP_Multiply`** (no cadence preview active) show **Series 2** candidates; plain cadence keys show **Series 1**.

---

## Full vowel lattice (reference)

Same information as the scholarly 4-column table; **onset** merges breath + diaeresis for Ottentos.

| Cadence ↓ / Onset → | *(none — medial)* | Smooth ᾿ | Rough ῾ | Diaeresis ¨ |
|---------------------|-------------------|----------|---------|-------------|
| **None** | α, ε, η, ι, ο, υ, ω | ἀ, ἐ, ἠ, ἰ, ὀ, ὐ, ὠ | ἁ, ἑ, ἡ, ἱ, ὁ, ὑ, ὡ | ϊ, ϋ |
| **Acute** | ά, έ, ή, ί, ό, ύ, ώ | ἄ, ἔ, ἤ, ἴ, ὄ, ὔ, ὤ | ἅ, ἕ, ἥ, ἵ, ὅ, ὕ, ὥ | ΐ, ΰ |
| **Grave** | ὰ, ὲ, ὴ, ὶ, ὸ, ὺ, ὼ | ἂ, ἒ, ἢ, ἲ, ὂ, ὒ, ὢ | ἃ, ἓ, ἣ, ἳ, ὃ, ὓ, ὣ | ῒ, ῢ |
| **Circumflex** | ᾶ, —, ῆ, ῖ, —, ῦ, ῶ | ἆ, —, ἦ, ἶ, —, ὖ, ὦ | ἇ, —, ἧ, ἷ, —, ὗ, ὧ | — |

### No-op catalog (illegal → state unchanged)

| Rule | Examples |
|------|----------|
| Two onsets on one nucleus | smooth ∧ diaeresis; rough ∧ diaeresis |
| Circumflex ∧ diaeresis | — entire circumflex × diaeresis column |
| Circumflex on short vowel | **ε, ο** — circumflex row/column |
| Smooth on word-initial **υ** | smooth column for **υ** |
| Diaeresis on non **ι, υ** | **α, η, ω, ε, ο** — diaeresis column / `KP_5` |
| Iota subscript off **α, η, ω** | `KP_2` on **ε, ι, ο, υ** |
| Onset on medial-only context | JSONL `allowed_positions` when implemented |

---

## Iota subscript (`KP_2`)

Stacks on **Series 1**, **Series 2**, or any **3×3** cell where the vowel is long **α, η, ω** — not part of the nine onset×cadence cells.

Examples (**η**): **ῃ, ῄ, ῂ, ῇ** (cadence-only); **ᾐ–ᾗ** (with breath); full NT forms **ᾴ, ᾲ, ᾷ**, **ἀρχῇ** `U+1FC7`, etc.

---

## Interaction modes (state machine)

### Fluent — preview omitted

```
MULTI_KEY          → NUM_LOCK = true (compose)
<vowel>            → active cell
KP_4|8|6|2|5       → grave | circumflex | acute | iota | diaeresis (legal only)
KP_/|*|5          → smooth | rough | diaeresis (legal only)
KP_+|KP_-         → commit combination layer | undo last committed layer (Add no-op if illegal)
KP_Enter           → emit glyph, NUM_LOCK = true (parked in compose)
```

Illegal key: **no-op** (cell and stack unchanged). Optional status cue only; no error modal.

### Composing — preview + combinatorial

```
MULTI_KEY          → NUM_LOCK = true
<vowel>            → active cell
NUM_LOCK           → PREVIEW = true
KP_Home            → reset to bare vowel
KP arrows|Begin    → same marks as 4 / 8 / 6 / 2 / 5 (legal: preview; illegal: no-op)
KP_/|*            → smooth | rough (Series 2 when alone; else combine)
KP_Prior|Next      → cycle valid previews
KP_Insert          → commit preview; combinatorial (onset and cadence order free)
KP_Prior|Next      → cycle combination previews
KP_End             → freeze selection; narrow Prior/Next to chosen branch
KP_Enter           → output; NUM_LOCK = true
```

---

## Special cases

| Case | Handling |
|------|----------|
| **ῥ** | `rho.jsonl` — rough onset only on word-initial **ρ** |
| **ῤῥ** | Medial double rho; smooth on first **ρ** where attested |
| **Monotonic** | Out of scope for this matrix (tonos + dialytika only) |

---

## Design notes (why this layout)

1. **3×3 matches the numpad idea.** Six keys (`4, 8, 6` × `/, *, 5`) enumerate every **legal onset×cadence** pair; illegal cells stay empty so the hardware teaches phonotactics.
2. **Diaeresis as third onset** avoids a fourth “bank” on `Num_Lock`. Syllable separation and breath are both “before pitch” in the operator’s head; only diaeresis shares the **acute/grave** dialytika-tonos pairs (**ΐ, ΰ**).
3. **Series 1 / 2 are medial and onset-only shortcuts**, not extra matrix dimensions—so `ἐν`, `λόγος`, and `ὁ` stay one or two taps without walking the 3×3.
4. **`KP_Add` / `KP_Subtract`** make “breath then cadence” vs “cadence then breath” equivalent in combinatorial mode, which matches `Insert` commit in preview.
5. **Preview optional** splits skill levels without two JSONL schemas: same `rules/*.jsonl`, different `state_machine` branch.
6. **Validator is single-sourced:** `rules/*.jsonl` legality drives fluent taps, `KP_Add`, and preview rings—illegal combinations are always **no-op**.

Phonetic cues on the status line remain per `*.jsonl` (`cue`, `label`).
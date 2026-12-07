# `poetry_journal/` — OCR Corpus & Graph-Port Enrichment Pipeline

Loads a nine-page poetry journal corpus (`cover` + `IMG_1725`–`IMG_1732`) into `kyrios`, runs five local Ollama (`llama3.2:3b`) enrichment roles across native `kyrios` tool ports (`7040`–`7044`), enforces `create-after` prerequisite ordering between page uploads, and exports verified GraphML and JSON snapshots.

## Directory layout

```text
load_kyrios.py              Direct SSH loader & audit-port (7038) readback verifier for hello-kyrios
kyrios-import-receipt.json  Verified import receipt from direct journal loading
images/                     Source page photographs (cover.jpg, IMG_1725.jpg .. IMG_1732.jpg)
ocr/
  pages/                    Per-page UTF-8 OCR transcriptions
  source-images.sha256      Pinned SHA-256 digests of the source photographs
  transcription.txt         Combined transcription
  overstrike-review.png     Visual crop reference for the three open operator overstrike rulings
exports/
  20261127T012143Z/         Baseline verified graph snapshot (graph.json, graph.graphml, index.html)
enrichment/
  boot_ingest.py            Sequential per-page uploader + ingestion/router/decoder tool-port runner
  boot_audit.py             Native trace-chain, upload-boundary, and spot-check export verifier
  check_boot_ingest.py      Host regression test for dropped replies, reconnect resume, and cold-boot refusal
  run.py                    Batch runner & labeled-fixture benchmark scorer (--ports host | ssh)
  ports.py                  ToolPorts bridge (host shared library libkyrios-tools.so or SSH transport)
  contracts.py              JSON output schemas and span-grounding checks for all five roles
  validation.py             Admission policy filter and policy SHA-256 digest
  results.py                Graph overlay builder, schema validator, and five journal spot checks
  lexicon.py                Local FreeDict French/German lookup helper for the language decoder
  benchmark.json            Ten labeled benchmark fixtures covering all router & decoder cases
  graph.schema.json         JSON Schema for the enriched graph overlay
  modelfiles/               Deterministic Ollama Modelfiles (llama3.2:3b, temp 0, seed 32, 4096 ctx)
  next_boot.py              One-shot worker waiting for SD removal and kyrios SSH readiness
  select_boot.py            Boot image selector helper
  stage_candidate.py        Candidate kernel SD staging helper
  runs/                     Saved batch & host-port replay artifacts
  boot-runs/                Verified sequential run exports (host/ rehearsal and ssh/ Pi 5 runs)
```

## Five-role pass order

1. **`ingestion` (`tool-ingestion`, port `7040`):** Extracts grounded basic mentions (credits, people, places, dates, subjects). In `boot_ingest.py`, each subsequent source page upload uses `7037 create-after <prev-ingestion-result-doc-id>` so `kyrios` refuses out-of-order or unreceipted writes.
2. **`router` (`tool-router`, port `7041`):** Flags source line/byte spans requiring specialized decoders.
3. **`song` (`tool-song`, port `7042`):** Extracts song titles, artist attributions, and explicit quotation-omission markers.
4. **`vulgar` (`tool-vulgar`, port `7043`):** Classifies profanity/expletive usage in context.
5. **`french_german` (`tool-french-german`, port `7044`):** Identifies French/German spans, supplies English glosses, and links cross-page fragments as proposed continuations.

Three ambiguous overstrikes (`IMG_1725` line 7, `IMG_1726` line 20, `IMG_1730` line 36) remain open for operator ruling (`poetry-journal/overstrikes`).

## Usage

Install dependencies into the repository `.venv/` and pull the base model on the bench:

```sh
ollama pull llama3.2:3b
.venv/bin/python -m pip install -r poetry_journal/enrichment/requirements.txt
```

Run the host batch & benchmark against the compiled C graph library (`kyrios/_build/host/libkyrios-tools.so`):

```sh
.venv/bin/python poetry_journal/enrichment/lexicon.py
.venv/bin/python -B poetry_journal/enrichment/run.py --ports host \
  poetry_journal/exports/20261127T012143Z/graph.json
```

Run sequential page-by-page ingestion against a freshly booted `kyrios` Pi 5 over SSH (via `onyx` jump host configured in `load_kyrios.py`):

```sh
.venv/bin/python -B poetry_journal/enrichment/boot_ingest.py --transport ssh
```

Run the host reconnect/interruption regression check using an existing checkpoint:

```sh
.venv/bin/python -B poetry_journal/enrichment/check_boot_ingest.py \
  poetry_journal/enrichment/boot-runs/host/5828f94a0f3e7f53/a9d2a7b7eb6df37b/jobs.json
```

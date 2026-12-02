# Early tooling for kyrios graph enrichment with Llama 3.2

Run the journal through five local Ollama roles, one OCR page per call. The bench performs inference. Kyrios supplies document identities, addresses tool calls inside their spaces and records their results. The first corpus is the cover and eight interior pages in the verified export through trace `df`. An open reading belongs to the operator. [Source snapshot](poetry_journal/exports/20261127T012143Z/graph.json)

## Sequential journal boot

The Pi boots the kyrios kernel from SD with the document clock off. Its graph starts in RAM. The bench waits for that SD to leave its reader and for the pinned kyrios SSH endpoint to come up through `heuristic-friction`. Each physical boot gets a separate model checkpoint and export directory. [Boot worker](poetry_journal/enrichment/next_boot.py)

1. In catalog order, upload one page's OCR text and its manifest. Kyrios assigns the current labels and the bench reads the bytes back.
2. Submit that page to the ingestion port, run the local Llama ingestion agent, and read back its committed result. Every subsequent source write names the preceding ingestion result as a native `create-after` prerequisite. A dropped response can be retried. A cold graph refuses a command that depends on a missing receipt.
3. After the ninth ingestion, publish the open overstrike list and journal index. Route all nine pages, then run the flagged song, vulgar-language and French/German decoders in role order.
4. Export the running graph, including tool spaces, parent results and evidence. Verify the native trace chain, the eight upload boundaries, the evidence byte spans and the journal spot checks. The three unclear overstrikes stay open for the operator. [Sequential scheduler](poetry_journal/enrichment/boot_ingest.py) · [Native trace and export verification](poetry_journal/enrichment/boot_audit.py)

The one-shot bench worker is named `kyrios-next-journal-boot.service`. Follow it with `journalctl --user -fu kyrios-next-journal-boot.service`. To start or resume this workflow manually while the Pi is reachable, run the following from the project root.

```sh
.venv/bin/python -B poetry_journal/enrichment/boot_ingest.py --transport ssh
```

The hardware export is written under `poetry_journal/enrichment/boot-runs/ssh/<boot>/<run>/`. Open `enriched.graphml` to examine the graph. `graph.json` holds the native tables and bytes. `boot-receipt.json` gives the create positions for every page and ingestion result in decimal. The console prints those positions in hexadecimal.

**First physical run, 26 November 2026.** The Pi committed nine OCR pages and 25 tool results. All eight upload boundaries and five journal spot checks passed. The live 219-event record matched the export byte for byte through trace `db`, with zero rho events. The merged graph contains 150 nodes and 276 edges. Three overstrike readings remain open for the operator. [Physical graph](poetry_journal/enrichment/boot-runs/ssh/5c3440f260853ce9/b1112e521b513148/enriched.graphml) · [Native snapshot](poetry_journal/enrichment/boot-runs/ssh/5c3440f260853ce9/b1112e521b513148/graph.json) · [Physical run receipts](poetry_journal/enrichment/boot-runs/ssh/5c3440f260853ce9/b1112e521b513148/boot-receipt.json)

The selected SD kernel is `kyrios-seq-2df9f02053cd.img`. Two Pi builds produced identical bytes. The card holds the previous selector at `kyrios-tools/sequential-2df9f02053cd/previous-config.txt`. Copying that file back to `config.txt` on the mounted boot partition restores the previously booted image. [SD readback and rollback hashes](poetry_journal/enrichment/boot-runs/host/5828f94a0f3e7f53/a9d2a7b7eb6df37b/sd-activation.json)

In the live Llama bench rehearsal, kyrios recorded the cover’s ingestion result at 23 and the first text part of the next page at 25. All eight boundaries passed, with 25 calls, five passing journal spot checks and zero rho events. Losing the reply for the third page and reconnecting repeated zero inferences. Replaying the completed sequence added zero documents. [Boot receipts](poetry_journal/enrichment/boot-runs/host/5828f94a0f3e7f53/a9d2a7b7eb6df37b/boot-receipt.json) · [Reconnect test](poetry_journal/enrichment/boot-runs/host/5828f94a0f3e7f53/a9d2a7b7eb6df37b/restart-check.json) · [Bench graph](poetry_journal/enrichment/boot-runs/host/5828f94a0f3e7f53/a9d2a7b7eb6df37b/enriched.graphml)

## First verified run

The nine journal pages took 25 calls. The full batch, including ten labeled benchmark pages, took 56. All five roles used the local 3B Q4_K_M model with manifest digest `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72`. [Page calls and model digests](poetry_journal/enrichment/runs/8c2fc4d6a6d7507d/jobs.json)

| Role | Journal calls | Observed result |
| --- | ---: | --- |
| Ingestion | 9 | 28 grounded basic relations. On IMG_1730 the proposed basic mentions failed the evidence or type checks. Its decoder findings are available. |
| Router | 9 | Six pages went to a decoder. IMG_1730 went to both the song and vulgar-language roles. |
| Song | 2 | The source credits Bruce Springsteen on IMG_1730 and Cat Stevens on IMG_1731. Both song titles remain unknown. |
| Vulgar language | 3 | The decoder examined usage on IMG_1727, IMG_1728 and IMG_1730. |
| French/German | 2 | IMG_1725 line 29 ends with *Ich bin* (“I am”). IMG_1726 line 1 begins with *müde* (“tired”). Each reading has its own byte range and the graph links the two pages through a proposed continuation. |

The merged GraphML has **83 nodes and 129 edges**, including the original 47 nodes and 90 edges. The overlay added 36 nodes and 39 edges. All three operator OCR rulings remain open. A source check rejected the proposed song title “The World” from line 7 of IMG_1730. The omission marker is on line 15 and the artist credit is on line 16. The model checkpoint keeps the proposal for inspection. Graph admission and the native result both use the checked reading. [Enriched GraphML](poetry_journal/enrichment/runs/8c2fc4d6a6d7507d/enriched.graphml) · [Evidence-bearing overlay](poetry_journal/enrichment/runs/8c2fc4d6a6d7507d/enrichment.json) · [Admission rules](poetry_journal/enrichment/validation.py)

All **44 fixture checks** and **five journal spot checks** passed. The schema checks rejected all five deliberately malformed graphs. Across the ten fixtures the router correctly flagged four song pages, two vulgar-language pages and five French/German pages, with zero page-level false positives or false negatives. These figures measure a small regression suite. The source checks caught both an adverb chosen across a page break and a title suggested from unrelated prose. [Scored results](poetry_journal/enrichment/runs/8c2fc4d6a6d7507d/benchmark-results.json)

## Pass order and contracts

| Pass | Pages admitted | Result |
| --- | --- | --- |
| 1 · Ingestion | Every page in catalog order | Basic graph relations grounded in printed credits, named works, people, places, dates and distinctive subjects. A shared spelling can link mentions across pages. |
| 2 · Router | Every page after ingestion finishes across the batch | Three independent lists of source spans for song references, vulgar usage and French/German. A page may take several routes or none. |
| 3 · Song decoder | Pages with song evidence | Distinguish title, attribution and recorded quotation omission. Store a title or artist when its name can be located on the page. Unknown metadata stays empty. |
| 4 · Vulgar-language decoder | Pages with vulgar-language evidence | Identify the expression's use and give a short contextual gloss. Preserve its original spelling and distinguish an exclamation, intensifier, insult, literal use or dismissal. |
| 5 · French/German decoder | Pages with foreign-language evidence | Identify the language and translate the visible expression into English. Translate a page-edge fragment independently. Join two edge readings only as a proposed continuation, with evidence from both pages. |

All five Modelfiles use `llama3.2:3b`, a 4,096-token context, seed 32 and temperature zero. The scheduler finishes each row across the corpus before advancing. It retains the current role between calls and skips a decoder on pages without a cue. One Ollama runner can serve the batch. [Modelfiles](poetry_journal/enrichment/modelfiles) · [Ollama Modelfile specification](https://docs.ollama.com/modelfile) · [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)

## Evidence and graph schema

The input reader follows the catalog's page labels and reassembles the text parts in order. It verifies the native document hashes, lengths and page text SHA-256 before exposing numbered text to a model. Checkpoints carry the native document ID, source hash, role digest and execution order. Repeating a completed batch reuses matching checkpoints. [Batch runner](poetry_journal/enrichment/run.py)

Each proposed edge identifies its producer, source document, text hash, one-based line and half-open UTF-8 byte range. Slicing the original bytes must reproduce the evidence. The overlay uses the existing page IDs, adds mention and reading nodes, and represents each open OCR ruling separately. A dismissed reading retains its decision for examination. A source marker is evidence that a quotation was omitted. The song decoder can attach a printed attribution while leaving the quoted words omitted. The photographs stay on the bench. [Graph schema](poetry_journal/enrichment/graph.schema.json) · [Graph construction and checks](poetry_journal/enrichment/results.py)

The router considers candidate spans and also discovers additional spans. Source rules handle printed credit lines, explicit editorial markers and literal place names in travel contexts. The language decoder receives English senses from local FreeDict dictionaries. When foreign text touches both edges of consecutive pages, the second call also receives the preceding grounded fragment. After a linking verb, adjective senses help the model select the correct English form. Each page keeps its own translation and evidence range. [Evidence contracts](poetry_journal/enrichment/contracts.py) · [Local dictionary reader](poetry_journal/enrichment/lexicon.py)

## Minimum benchmark

Run the labeled fixtures through the same five roles as the journal. Expected answers stay in the scoring code's input. The model sees only the page and its task. Cases cover printed credits, a named song with an artist, an anonymous omission, a mild expletive, a French utterance, German split across consecutive pages, ordinary English and a page taking all three routes. A successful run must also resolve every graph endpoint, reproduce each evidence span from its source, retain all three open journal readings and observe the stage barriers. [Benchmark fixtures](poetry_journal/enrichment/benchmark.json)

Report route true positives, false positives, true negatives and false negatives separately for each category. Check bibliographic fields, the function of profanity, the language and English gloss, and both source pages of a proposed continuation. Five deliberately broken graphs test rejection of a dangling endpoint, duplicate identity, bad byte range, incorrect source digest and unknown relation. The score applies to the fixed fixtures. Five separate spot checks cover the journal's German fragments and adjacent music credits.

## Native tool calls and the SD card

At the next ingest the operator opens `tool-ingestion`, `tool-router`, `tool-song`, `tool-vulgar` and `tool-french-german` through `7037 open-tool <space>`. Kyrios assigns a free tool slot and logical port when each new space opens. Reopening a space returns its existing port. The bridge reads the assigned ports from the native ledger. SSH transports the existing graph console. The five port numbers address spaces inside that console. [Native space registration](kyrios/system/store.c) · [Console entry point](kyrios/system/interact.c)

The bench scheduler submits a `call/<batch>/<page>` in the selected space before inference. The batch name combines the model run ID and admission-policy digest so rechecking a bibliographic claim produces a distinguishable result. The envelope names the page ID, source text hash, model digest and upstream result. A decoder also carries the digest of the selected cues. The worker stores its validated result in parts of up to 830 bytes and publishes the `result/<batch>/<page>` manifest last. This fits the 1,024-byte console requests. Each native space admits up to 64 documents. The worker verifies each part through the audit interface. The run and page IDs allow an interrupted transfer to resume. [Port bridge](poetry_journal/enrichment/ports.py)

The final admission pass reused the 56 model checkpoints. The host kernel recorded and read back 25 journal calls through five tool ports, 7040–7044 in this run. Replaying the calls a second time added zero documents. The kernel regression also verified a single complete decay trace naming 145 flagged documents across tool spaces. [Native port receipts](poetry_journal/enrichment/runs/8c2fc4d6a6d7507d/port-run-host.json) · [Replay receipts](poetry_journal/enrichment/runs/8c2fc4d6a6d7507d/port-replay-host.json)

Two separate Pi builds produced the same 570,960-byte image, SHA-256 `58e1a374a02c48c802bb3a365cca9c3e3b21a3cc51e236f47d78d091560137a6`. The SD boot partition holds it as `kyrios-tools-58e1a374a02c.img`. Its candidate selector is `kyrios-tools/8c2fc4d6a6d7507d/candidate-config.txt`. At that staging, `config.txt` still selected the previously booted `kyrios-standalone.img`, SHA-256 `6018a113f93701c3f6d31950ca008d6b22889d47a12bcccf95d8acf4475670da`. [Historical SD readback receipt](poetry_journal/enrichment/runs/8c2fc4d6a6d7507d/sd-staging.json)

The sequential journal boot above supersedes the preload-first hardware procedure. The measurements in this section describe the earlier staged candidate. The working graph lives in RAM. The boot worker saves the verified export and results on the bench before a cold boot.

Scheduling currently belongs to the bench batch runner. Kyrios owns the port assignment and the request and result documents. Moving scheduling into kyrios would give the kernel ownership of the ready queue, phase barriers across concurrent batches, worker leases and retry after a worker disappears. The recorded parent-result IDs and cue digests provide inputs for testing that change.

## Running the tooling

Run these commands from the project root with Ollama serving on the bench's loopback interface. The batch creates each role from its Modelfile and records the exact model digest.

```sh
ollama pull llama3.2:3b
.venv/bin/python -m pip install -r poetry_journal/enrichment/requirements.txt
.venv/bin/python poetry_journal/enrichment/lexicon.py
.venv/bin/python -B poetry_journal/enrichment/run.py --ports host poetry_journal/exports/20261127T012143Z/graph.json
```

The `host` transport runs the same C graph implementation built into the Pi image. It restores the input documents from the export and exercises their actual port requests. To use the physical device after booting the candidate and loading the journal, choose `--ports ssh`. The worker resolves the current page labels from stable document IDs and verifies the text. The run directory contains page-call checkpoints, an enrichment overlay, merged GraphML, the benchmark and the native call receipts.

# `runtime/` — Early Rung 2 Python Port Prototype

Stdlib-only Python prototype of a single-space TCP port authority from Rung 2 bring-up, superseded by the freestanding C implementation in [`../kyrios/system/`](../kyrios/README.md).

## Contents

- `kyriosd.py` — Listens on a TCP port for newline-delimited JSON `health` and `arrive` frames, validates write-key fingerprints against [`../spaces/hello-kyrios.json`](../spaces/hello-kyrios.json), and appends hash-chained receipts via [`../ledger/receipt.py`](../ledger/README.md).
- `arrive.py` — CLI client for sending `health` or authenticated `arrive` requests to `kyriosd.py`.
- `test_rung2.py` — Self-contained unit/integration test suite exercising `kyriosd.py` grants, refusals, frame-size limits, and receipt chaining.

# `ledger/` — Prototype JSONL Receipt Validator

Stdlib-only Python ledger helper from early Rung 1/2 bring-up, used by [`../runtime/kyriosd.py`](../runtime/README.md) and [`../processes/hello-kyrios.sh`](../processes/README.md).

In the standalone bare-metal OS, trace recording and SHA-256 `prev` chaining are implemented directly in C in [`../kyrios/system/record.c`](../kyrios/README.md).

## Contents

- `receipt.py` — Validates required receipt fields and `parent_hash` continuity, and appends newline-delimited JSON receipts without modifying existing lines.

# `processes/` — Prototype Processor Wrapper

Early Rung 1 proof-of-concept processor script demonstrating a process hashing itself and appending an execution receipt via [`../ledger/receipt.py`](../ledger/README.md).

## Contents

- `hello-kyrios.sh` — Runs once, computes its own SHA-256 document digest, writes output, and records an append-only execution receipt.

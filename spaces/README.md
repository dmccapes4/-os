# `spaces/` — Prototype Space Manifest

JSON space configuration used by the early Rung 2 Python daemon ([`../runtime/kyriosd.py`](../runtime/README.md)).

In the standalone bare-metal OS, spaces (`kyrios`, `onyx`, `hello-kyrios`, and `tool-*`) are initialized and rendered in C by [`../kyrios/system/store.c`](../kyrios/README.md).

## Contents

- `hello-kyrios.json` — Port (`7037`), frame/document byte limits, quota, and write-key SHA-256 fingerprint for the Rung 2 `hello-kyrios` space prototype.

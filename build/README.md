# `build/` — Earlier Buildroot Configuration Fragments

Pinned Buildroot (`2026.08.1`) fetch and Kconfig-fragment scripts from earlier Linux-hosted bring-up experiments, retained for reference.

**The active standalone bare-metal Pi 5 build lives in [`../kyrios/`](../kyrios/README.md) (`make -C kyrios`).**

## Contents

- `buildroot/fetch_buildroot.sh` — Downloads and configures pinned Buildroot `2026.08.1` under `_build/` without requiring root.
- `buildroot/kyrios_lirvol.fragment` — Kconfig fragment over `raspberrypi5_defconfig`.
- `buildroot/merge_fragment.sh` — Merges a Kconfig fragment into an extracted Buildroot tree and runs `make olddefconfig`.

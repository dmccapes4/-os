# `kernel/` — Early Rung B0/B1 BCM2711 Bare-Metal Prototype

Minimal freestanding ARM64 UART/boot prototype (`kernel8.img`) written during early Rung B0/B1 bring-up for Raspberry Pi 4 (`BCM2711`).

**Superseded on Raspberry Pi 5 (`BCM2712`) by [`../kyrios/`](../kyrios/README.md).**

## Contents

- `src/boot.S`, `src/vectors.S`, `src/kernel.c`, `src/link.ld` — Minimal ARM64 entry, exception vectors, UART output, and linker script.
- `Makefile` — Builds `kernel8.img` with `aarch64-linux-gnu-gcc`.
- `extract_firmware.py` & `stage_boot_sd.sh` & `boot-sd/config.txt` — Helpers for extracting Pi 4 boot firmware and staging `kernel8.img` to a FAT boot partition.

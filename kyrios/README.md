# `kyrios/` — Standalone Bare-Metal ARM64 OS (Raspberry Pi 5)

`kyrios` is the bare-metal operating system and intelligence-graph port authority targeting the Raspberry Pi 5 (`BCM2712` / `RP1`). See [`../docs/KYRIOS.md`](../docs/KYRIOS.md) for the full console protocol and graph specification.

## Directory layout

```text
Makefile            Top-level build & bench verification targets
stage_card.sh       Stage and verify boot files + Ed25519 SSH keys on a mounted FAT partition
flash-kyrios.sh     Operator root helper to copy a rebuilt kyrios-standalone.img onto an SD card
boot/
  config.txt        Pi 5 bare-metal boot configuration (arm_64bit=1, kernel at 0x80000)
  kyrios-cmdline.txt Kernel command line staged alongside the image
kernel/             Freestanding C & ARM64 assembly primitives
  start.S           ARM64 entry point and stack/BSS initialization
  vectors.S         Exception vector table
  bcm2712.c         Early BCM2712 board/UART/framebuffer bring-up (diagnostic target)
  sha256.c/.h       Freestanding SHA-256 implementation
  walk.c/.h         Bounded integer walk state machine
  lib.c/.h          String, buffer formatting, and hex/decimal parsers
  diag.c/.h         Commissioning diagnostic status panel + 8x8 bitmap font (font8x8.h)
  link.ld           Linker script for the freestanding diagnostic image
system/             Platform-independent intelligence-graph core (compiled into Pi 5 & host builds)
  kyrios.h          Core structures (kdoc, kspace, ktrace, ksched) and limits (64 docs/space, 1024B line)
  store.c           RAM space allocator, deterministic document IDs, ports.json & address tables
  record.c          Append-only SHA-256 hash-chained JSONL trace log (record.jsonl)
  decay.c           rho decay clock, weight accrual, and eviction flagging (policy.jsonl)
  interact.c        Port command parser (7037 operator, 7038 onyx audit, open-tool, create-after)
  console.c         4-page interactive TUI (Overview, Documents, Network, Audit)
  main.c            Power-on self-check (SHA-256 + walk), store initialization, and main turn loop
pi5/                Raspberry Pi 5 standalone target (Circle C++ BSP + wolfSSH/wolfCrypt)
  build.sh          Fetches/verifies pinned Circle, wolfSSH, wolfCrypt, and Pi 5 DTB deps; builds image
  Makefile          Standalone ARM64 link rules producing _build/standalone/kyrios-standalone.img
  board.cpp         Display, USB keyboard, Ethernet, mDNS (_ssh._tcp), and NVMe probe integration
  link_local.cpp/.h RFC 3927 IPv4 link-local probing/announcement (deterministic 169.254.42.1)
  ssh_console.c/.h  wolfSSH server transport wired to the kyrios console/command parser
  card.py           Atomic SD FAT staging, DTB SHA-256 verification, and Ed25519 host key management
  firmware.sha256   Pinned SHA-256 digests for Pi 5 device-tree blobs
host/               Linux host shared libraries, test fixtures, and regression suites
  host_board.c      Host memory/clock backend compiling system/ + kernel/ natively on x86_64/arm64 Linux
  test_kyrios.c     204-assertion C unit & integration suite (AddressSanitizer + UBSan)
  check_memory.py   Recomputes every table entry, SHA-256 chain link, and rho weight from raw memory
  check_tool_spaces.py  Tests dynamic 5-port tool registration (7040-7044) with clock off and clock on
  check_epistemic_frames.py  Tests measurement frame & assumption propagation rules (docs/ONYX.md)
  ssh_fixture.c     Local loopback wolfSSH server fixture for end-to-end OpenSSH client testing
  check_ssh.py      Verifies guest SSH commands, host keys, and interactive TUI over OpenSSH
  check_storage_recovery.py  Reference SQLite transaction/crash-recovery check against live run data
  check_subgraph_storage.py  Bounded-memory range-read & GraphML neighbor traversal fixture
  requirements.txt  Python dependencies for host checks and card staging (cryptography)
```

## Building and testing

Install host Python dependencies into the root `.venv/` once:

```sh
python3 -m venv ../.venv
../.venv/bin/python -m pip install -r host/requirements.txt
```

Run from the repository root or inside `kyrios/`:

```sh
make -C kyrios               # Build _build/standalone/kyrios-standalone.img
make -C kyrios check         # Run C ASan/UBSan suite + memory, tool-space, decay, and frame checks
make -C kyrios check-ssh     # Build host wolfSSH fixture and verify against OpenSSH client
make -C kyrios diagnostic    # Build minimal freestanding _build/kyrios-v0.0.0.img
make -C kyrios clean         # Remove _build/
```

## Staging an SD card

For initial card provisioning (stages `config.txt`, `kyrios-standalone.img`, `kyrios-cmdline.txt`, verified Pi 5 DTBs, card Ed25519 host key, and bench Ed25519 client public key):

```sh
./kyrios/stage_card.sh /path/to/mounted/boot-partition "$HOME/.ssh/id_ed25519.pub"
./kyrios/stage_card.sh --verify /path/to/mounted/boot-partition "$HOME/.ssh/id_ed25519.pub"
```

To update `kyrios-standalone.img` in place on an already-staged SD card inserted into the workstation (must be run by the operator):

```sh
sudo bash kyrios/flash-kyrios.sh
```

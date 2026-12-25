# `_cur.os::onyx-ox)`

Bare-metal ARM64 intelligence-graph operating system (`kyrios`), audit supervisor (`onyx`), graph-enrichment pipeline (`poetry_journal`), polytonic Greek keypad editor & study workbench (`ottentos`), crystal-less RP2350 BLE voltmeter (`pico2w-meter`), and handheld Linux target configuration (`gadget`).

## System overview

For the current handheld/camera work, start with [Krotoa](krotoa/README.md),
[Adelaine](fleet/adelaine/README.md), [Gadget](gadget/README.md), and the
[workstation photo service](krotoa/photo_service/README.md). These run on
ordinary Linux filesystems; they are distinct from the bare-metal `kyrios`
kernel. Routine app changes use Git and targeted SSH deployment, not reflashing.

The [ONN 7 Core Arch bootstrap](fleet/onn7core/README.md) now boots native
Arch Linux ARM from microSD with USB SSH. Its stock kernel and vendor drivers
remain in place. The tablet is [Minnakht](fleet/minnakht/README.md), with stock
Linux tools and a local fleet hub. [Fleet terminals over BLE](fleet/ble-terminal/README.md)
carry normal authenticated SSH without requiring a shared Wi-Fi network.
The replacement [blessh fleet transport](fleet/blessh/README.md) unifies terminals,
camera commands and image transfer through upstream blessh and normal SSH.
It is staged for migration; field deployment and physical radio tests are pending.
The earlier custom BLE provider is retired for new installations. Historical
Minnakht → Gadget login, stream integrity and concurrent terminal channels
passed live tests; tablet cold-boot radios, landscape and secure Badwolf startup
remain under qualification. A tablet reboot now preserves USB access and powered
Bluetooth with zero failed services; the desktop remains off during display work.

As of 14 December 2026, local Adelaine → Krotoa photo retrieval works with a
temporary hotspot and SSH. Lighttpd is retired, the hotspot is off while idle,
and the public request listener is connected over cellular. No new photo
request or hotspot test was started.
See [the request runbook](krotoa/PHOTO_REQUESTS.md) for qualification limits.

| Subsystem | Role | Code & Specs |
| --- | --- | --- |
| **kyrios** (`lirvol`, Raspberry Pi 5) | Bare-metal ARM64 kernel and intelligence-graph port authority. Owns document spaces, port assignments, `rho` decay policy, and the hash-chained trace record (`record.jsonl`). Accessible via local HDMI + USB keyboard, UART, and `wolfSSH` over Ethernet. | [`kyrios/`](kyrios/README.md) · [`docs/KYRIOS.md`](docs/KYRIOS.md) |
| **onyx** (`valseir`, Raspberry Pi / Kali Linux) | Audit machine and planned boot-source supervisor connected to `kyrios` over direct Ethernet, UART, and SWD. Reads `kyrios` via audit port `7038` without adding interaction traces or decay weight. | [`docs/ONYX.md`](docs/ONYX.md) · [`fleet/`](fleet/README.md) · [`tools/`](tools/README.md) |
| **poetry_journal** (bench → `kyrios`) | OCR ingestion, five-role local Llama 3.2 enrichment pipeline, native tool-port bridge (`7040`–`7044`), and verified host/SSH run exports. | [`poetry_journal/`](poetry_journal/README.md) |
| **ottentos** (desktop / peripheral bench) | Standalone SDL2 (`pygame`) polytonic Greek editor, 3×3 Onset × Cadence JSONL phonotactic engine, spoken 15-accent tutorial, and Logeion / MorphGNT / local-LLM study workbench. | [`ottentos/`](ottentos/README.md) · [`ottentos/BREATH_CADENCE_MATRIX.md`](ottentos/BREATH_CADENCE_MATRIX.md) |
| **pico2w-meter** (`herrij`, Pico 2 W `RP2350`) | Freestanding `ROSC`-clocked BLE 5.2 / `UART0` 3-channel ADC voltmeter whose internal ring oscillator is disciplined in Q28 fixed-point against `CYW43439` `37.4 MHz` BLE connection events. | [`pico2w-meter/`](pico2w-meter/README.md) |
| **gadget** (RetroFlag GPi Case 2W, Pi Zero 2 W) | Kali ARM32 terminal, stock tmux/dialog utilities and controller input. The earlier Debian reader/app build is preserved separately for Talent. | [`gadget/kali/`](gadget/kali/README.md) · [earlier reader](gadget/README.md) |
| **krotoa** (Moto G Play 2024, fogona) | Debian ARM64 phone, USB maintenance, cellular service and on-demand Adelaine photo relay. | [`krotoa/`](krotoa/README.md) |
| **adelaine** (Pi Zero 2 W, Armbian) | Vivitar USB camera, Whisplay display and Grafo keyboard. Verified single-JPEG retrieval from Gadget over BLE, including interrupted-link recovery. Capture requires the USB camera's webcam mode. Older DietPi deployment is historical. | [replacement BLE setup](fleet/adelaine/ble-status/README.md) · [earlier stack](fleet/adelaine/README.md) |
| **minnakht** (ONN 7 Core, MT8786/MT6768) | Native Arch Linux ARM on SD, USB maintenance and peripheral hub under hardware qualification. | [`fleet/minnakht/`](fleet/minnakht/README.md) |

## Repository layout

```text
docs/            Explicit interface & contract specifications (KYRIOS.md, ONYX.md)
kyrios/          Standalone Pi 5 bare-metal OS (C graph core, ARM64 kernel, Circle/wolfSSH BSP, host test suite)
poetry_journal/  Journal OCR corpus, kyrios loader, Llama 3.2 tool-space enrichment, and verified graph exports
ottentos/        Polytonic Greek Pygame editor, JSONL phonotactic rules, audio/lexicon workbench, and matrix spec
pico2w-meter/    RP2350 crystal-less ROSC BLE 5.2 voltmeter & BLE connection-interval clock discipline firmware
gadget/          GPi Case 2W (Pi Zero 2 W) KMS config, English X11 launcher, Koine Greek Reader, and labeled images
fleet/           Device services (Adelaine) and hardware debug configurations (OpenOCD BCM2712 SWD)
krotoa/          Linux phone builds, on-demand photo relay, workstation photo inbox and evidence
tools/           Bench provisioning, network bridge, serial, and SD utility scripts
kernel/          Earlier Rung B0/B1 BCM2711 bare-metal UART prototype (superseded on Pi 5 by kyrios/)
runtime/         Earlier Rung 2 Python TCP port/arrival prototype (superseded by kyrios/system/)
ledger/          Standalone Python JSONL receipt validator from early prototype rungs
processes/       Early proof-of-concept processor wrapper script (hello-kyrios.sh)
spaces/          Early JSON space manifest prototype (hello-kyrios.json)
build/           Pinned Buildroot configuration fragments from earlier Linux-hosted bring-up experiments
```

Non-code documents — design essays, gameplans, hardware teardowns, milestone reports, reflections, and historical audits — live outside this repository under `~/dev/docs/` and `~/dev/evictions/-os/`.

## Quickstart: build, test, and stage `kyrios`

Run from the repository root using the project virtual environment (`.venv/`):

```sh
# Build the standalone Pi 5 SD kernel image (kyrios/_build/standalone/kyrios-standalone.img)
make -C kyrios

# Run the host C + Python graph, memory, decay, epistemic-frame, and SSH regression suites
make -C kyrios check check-ssh

# Stage and verify a mounted FAT boot partition with an Ed25519 public key
./kyrios/stage_card.sh /path/to/mounted/boot-partition "$HOME/.ssh/id_ed25519.pub"
./kyrios/stage_card.sh --verify /path/to/mounted/boot-partition "$HOME/.ssh/id_ed25519.pub"
```

## Graph concepts

- **Spaces & ports:** Memory is partitioned into bounded spaces (`kyrios`, `onyx`, `hello-kyrios`, and on-demand `tool-*` spaces) addressed through decimal port numbers (`7037` operator, `7038` audit, `7040`–`7044` tool spaces).
- **Operations & traces:** An **interaction** is a request arriving at a port; an **action** is `kyrios`'s `done` or `refused` outcome. Every trace after the first chains the SHA-256 digest (`prev`) of the preceding trace line in `record.jsonl`.
- **Clews:** A document's **clew** (`7038 clew <space> <label>`) is the ordered slice of traces naming that document.
- **Zero-perturbation audit:** Inspection reads on port `7038` (`record`, `table`, `read`, `clew`, `eth`) write no trace and add no `rho` decay weight.

## Standing engineering rules

- **Append-only history:** Never edit a trace or receipt in place; corrections are new entries in the lineage. Grants and refusals are both traced with explicit reasons.
- **No agent `sudo`:** Agents never invoke `sudo` on the host. When root privileges are required (mounting/flashing removable media), provide a self-contained script for the operator to inspect and run.
- **Isolated Python:** All Python dependencies and invocations run inside project `.venv/` environments (`kyrios/host/requirements.txt`, `poetry_journal/enrichment/requirements.txt`); never use system `pip`.
- **Hardware evidence:** Do not declare target functionality operational without physical hardware verification. Preserve UART and SWD (`DAP-Link V2`) observability, and do not modify Pi 5 boot EEPROM.

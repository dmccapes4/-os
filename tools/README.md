# `tools/` — Bench Provisioning & Diagnostic Scripts

Operator and bench scripts for provisioning `onyx` (`valseir`), bridging Ethernet/serial links, and earlier Linux-based bring-up checks. Scripts that mount block devices or configure host networking require root and are meant for the operator to inspect and run directly.

## `onyx` (`valseir`) provisioning & link utilities

| Script | Purpose |
| --- | --- |
| `valseir_provision_onyx.sh` | Provision Kali Linux on `valseir` (`onyx`) for audit duty |
| `valseir_install_tools.sh` | Install packet-capture, serial, and OpenOCD/GDB audit packages on `onyx` |
| `valseir_install_input.sh` | Configure local input/display packages on `valseir` |
| `valseir_br0.sh` / `valseir_br0_nm.sh` | Configure `br0` / NetworkManager Ethernet bridge for direct-cable link to `lirvol` |
| `valseir_enable_uart.sh` / `valseir_serial_free.sh` | Enable UART and release serial getty on `valseir` |
| `valseir_console_boot.sh` / `valseir_sd_fix_boot.sh` / `valseir_sd_step1.sh` | Boot console and SD boot-partition helpers for `valseir` |
| `valseir_kyrios_serial.py` | Python serial line client for talking to `kyrios` over UART |
| `valseir_eth_check.py` / `valseir_eth_send.py` | Raw/link Ethernet connectivity probes from `valseir` |
| `ssh_run.py` | Non-interactive SSH command helper |
| `build_reef_key_rescue.py` | Re-key the reviewed Reef RAM rescue without flashing or mounting phone storage |

## Earlier Linux / toolchain bring-up scripts (historical)

| Script | Purpose |
| --- | --- |
| `install_toolchain_bookworm.sh` | Verify/install ARM64 cross-compilation toolchain packages on Debian Bookworm |
| `flash_kali_card.sh` / `flash_kyrios_card.sh` / `flash_spec_card.sh` | Earlier SD imaging scripts from pre-standalone Linux bring-up |
| `first_boot_kyrios.sh` / `first_boot_specs.sh` / `check_first_boot.sh` | First-boot hardware survey scripts from initial board qualification |
| `lirvol_processing_check.sh` / `lirvol_sd_step1.sh` | Earlier `lirvol` SD and processing verification scripts |

For building and staging the current standalone bare-metal `kyrios` Pi 5 image, use [`../kyrios/Makefile`](../kyrios/Makefile) and [`../kyrios/stage_card.sh`](../kyrios/stage_card.sh) instead.

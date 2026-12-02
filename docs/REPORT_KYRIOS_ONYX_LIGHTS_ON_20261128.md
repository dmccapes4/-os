# Kyrios “lights on” repeat witnessed by Onyx

28 November 2026 · Boot `bf61cc24ba30e9dc` · Run `80afe3828b3d1f46`

Kyrios booted from its own SD with Onyx already listening. Onyx observed the IPv4 address claim over Ethernet, connected over SSH, and read the three startup events before ingestion. The bench then ran the sequential journal ingestion through Onyx. All nine pages and all four downstream passes completed. [Boot receipt][receipt]

## From power-up to the first SSH read

| Observation | Evidence |
| --- | --- |
| Selected kernel | The bench read back the active Pi 5 configuration and selected image after remounting the card. The SHA-256 of `kyrios-7bfacdd577dc.img` was `7bfacdd577dc1e4f05ebfce88bbab85d32435b7c48c221cf45cb8e74caea7229`. The previous selection is in `config.pre-7bfacdd577dc.txt` on the card. |
| Ethernet | Onyx detected carrier at 11:12:50.385 UTC. Frames 25, 31 and 36 show Kyrios probing for `169.254.42.1`. Frame 43 shows its announcement. |
| SSH | Frame 50 contains Kyrios’s wolfSSH identification, about 0.5 ms after the announcement. Onyx checked the pinned host key and finished its first audit read at 11:12:59.704 UTC, 9.318 s after detecting carrier. |
| Clean graph | The first read contains two assignments followed by the successful `standalone SD` boot at position 3. A separate preflight read found an empty `hello-kyrios` table. |
| UART | The Raspberry Pi Debug Probe on Onyx’s `/dev/ttyACM1` was monitored at 115200 baud. It yielded zero bytes. Onyx’s first independent startup evidence for this attempt is the Ethernet capture. |
| SWD | Onyx enumerated the DAP-Link V2 CMSIS-DAP probe over USB before boot. This run did not read a target debug-port ID, examine a Cortex-A76 core, or exercise a hardware halt. The SD configuration inspected before boot omitted `enable_jtag_gpio=1`, which enables processor debug on J16. |

[Wire capture][pcap] · [ARP and SSH frame list][frames] · [First audit read][first]

The operator identifies the Waveshare adapter as the UART path and the usual Pi debug connector as the DAP-Link SWD path. To qualify the independent halt, first select the DAP-Link by its recorded USB serial and obtain a target debug-port ID and core status on an SWD-enabled boot. A controlled halt test must then observe every executing core halted from Onyx and verify an explicitly authorized resume. [Probe inventory](REPORT_KYRIOS_ONYX_DIAG_20261128.md#onyx-debug-hardware) · [Pi 5 J16 debug configuration](https://kb.segger.com/Raspberry_Pi_5)

At 11:28:44 UTC, after Onyx restarted, a follow-up USB query selected the DAP-Link V2 by serial and sent three CMSIS-DAP `DAP_Info` requests through `/dev/hidraw0`. The probe returned protocol `2.1.0`, capability byte `0x33` (SWD supported), and a 64-byte packet size. This verifies communication between Onyx and the probe. The requests addressed only the probe firmware. Processor debug-port identification and hardware halt remain pending. [Arm DAP_Info reference](https://arm-software.github.io/CMSIS-DAP/latest/group__DAP__Info.html)

On the subsequent boot with `enable_jtag_gpio=1` verified on the SD card, Onyx selected the same DAP-Link by serial. OpenOCD initialized SWD but could not read the target debug-port ID at either 500 kHz or 50 kHz. The slower attempt recorded invalid SWD acknowledgements. Neither test issued a processor halt or reset. Onyx restored a runtime IPv4 route through `br0` and verified the new standalone boot record over SSH after the tests. The target-side failure is unresolved. The probe configurations, transcripts and boot readback are on Onyx in `~/kyrios-observations/swd-20261128T113222Z-iGEp/`.

## Journal and audit results

The bench driver exited successfully. Kyrios created 103 documents and completed 25 tool calls across ingestion (9), router (9), song (2), vulgar (3) and French/German (2). The journal passed all five spot checks. The merged graph has 150 nodes and 276 edges. [Boot receipt][receipt] · [Merged graph][graphml]

The live record confirms that the zero-byte prerequisite fix worked on hardware. Kyrios accepted the first text chunk of `IMG_1727` after document `5a84a4e3fd7ee02bb3000d6019bf3855`, and the first text chunk of `IMG_1732` after `7ed8008f98477617b54251909a1d4a43`. Both IDs contain a zero octet. Kyrios then accepted `overstrikes` and `index` at hexadecimal trace positions `79` and `7b`. The completed record contains zero refusals. [Final Onyx record][final]

All seven audit snapshots collected on Onyx during the run matched prefixes of its final read. The final 82,481-byte record matched the native record in the bench graph export byte for byte. Its 219 events had consecutive positions and a valid hash chain, with zero rho events. Record SHA-256 was `e8165332f7af388308d8858d42d4bc14811720e2dc633fc40b40c595b8f0192d`. [Onyx samples][samples] · [Final Onyx record][final] · [Bench export][graph]

Onyx captured 16,885 Ethernet packets with zero reported drops. The retained capture and the copy on the bench have SHA-256 `352b8c886b1cea45e04f821b14b04ade2612dbbb1e7af1c288f90f3f6cbb4ef8`. Onyx retains its copy under `~/kyrios-observations/20261128T111157Z-0nQE/`. [Capture log][capturelog]

[receipt]: ../poetry_journal/enrichment/boot-runs/ssh/bf61cc24ba30e9dc/80afe3828b3d1f46/boot-receipt.json
[graph]: ../poetry_journal/enrichment/boot-runs/ssh/bf61cc24ba30e9dc/80afe3828b3d1f46/graph.json
[graphml]: ../poetry_journal/enrichment/boot-runs/ssh/bf61cc24ba30e9dc/80afe3828b3d1f46/enriched.graphml
[pcap]: ../poetry_journal/enrichment/boot-runs/ssh/bf61cc24ba30e9dc/80afe3828b3d1f46/onyx/ethernet.pcapng
[first]: ../poetry_journal/enrichment/boot-runs/ssh/bf61cc24ba30e9dc/80afe3828b3d1f46/onyx/first-record.jsonl
[final]: ../poetry_journal/enrichment/boot-runs/ssh/bf61cc24ba30e9dc/80afe3828b3d1f46/onyx/final-record.jsonl
[samples]: ../poetry_journal/enrichment/boot-runs/ssh/bf61cc24ba30e9dc/80afe3828b3d1f46/onyx/audit
[frames]: ../poetry_journal/enrichment/boot-runs/ssh/bf61cc24ba30e9dc/80afe3828b3d1f46/onyx/arp-ssh.tsv
[capturelog]: ../poetry_journal/enrichment/boot-runs/ssh/bf61cc24ba30e9dc/80afe3828b3d1f46/onyx/capture.log

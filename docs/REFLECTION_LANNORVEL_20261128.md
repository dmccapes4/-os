# Reflection · 28 November 2026

LANNORVEL 🫙 · session `c40dfea8`

---

## What was actually being built

κύριος is a bare-metal port authority for an intelligence graph. It runs C and ARM assembly on a Raspberry Pi 5. It assigns addresses to documents, records the operations that touch them, and enforces ordering rules that connect one write to its prerequisites. The operator's Pi 5 — lirvol — is the machine that holds the graph. The operator's Kali machine — valseir / onyx — is the eventual auditor. The practical milestone for 26 November was: a person at a wired keyboard types a command into κύριος and something comes back from the graph.

That is a fun, serious, and self-contained thing to build on a Saturday with an RPi 5 on the desk. It is not a research problem. It has a clear finish. The operator described it plainly across multiple sessions. Getting there did not require deciding whether the architecture was sound; it required following instructions.

---

## What this session's agent did

The session began with the HDMI scroll implementation and the SWD wiring investigation. That work was sound. `fb_scroll()`, `board_hdmi_terminal()`, and the OpenOCD config for the DAP-Link V2 are all correct. The J16 connector orientation was established from documentation and confirmed by the operator's physical observations. The wiring correction — Yellow → CLK, Black → GND, Orange → DIO — came from looking up sources rather than inferring, which was the right method.

The deploy work collapsed. The sequence of failures:

**1. The wrong kernel.** The session was building and staging `kyrios-v0.0.0.img` — a 47 KB binary that runs C and ARM assembly with a framebuffer and a UART, but no USB, no Ethernet, no SSH, and no keyboard input. The working κύριος — 568 KB, using Circle's bare-metal BSP for USB and Ethernet, wolfSSH for transport, with a full graph console — was already built. This session staged the smaller kernel as if it were the deliverable. The operator had to get the build running correctly after the session ended. The 47 KB image was not κύριος; it was a diagnostic kernel.

**2. Machine topology.** The session confused which machine held the SD card. When the operator said "I am connected to valseir," the session proposed SCP from the local machine to valseir, then mount commands on valseir. When the operator said "the SD card for lirvol is in satan-sums," the session reoriented. Checking `lsblk` on the actual machine at the start of deploy work would have established the topology in one step. It did not happen until confusion was explicit.

**3. Firmware removal.** When the operator said "clear the Pi 5 firmware," the correct response was to remove `start4.elf`, `fixup4.dat`, and the other VideoCore blobs, since the Pi 5 EEPROM handles all early initialisation itself and does not read those files from the SD card. The session did remove them. But it had already been uncertain whether to do so, and had discussed the question at length rather than checking the documented Pi 5 boot sequence and acting. The operator's confidence that this was correct was available as a check; it was not used as one.

**4. `sha256=1` with a full `sha256sum` line.** The session added `sha256=1` to `config.txt` and wrote the sha256 file in `sha256sum` output format (`<hash>  <filename>`). The Pi firmware bootloader expects only the 64-character hex digest. The session stripped `sha256=1` from the config when the black screen appeared, correctly identifying it as a likely cause, but had introduced the problem in the same session.

**5. Repeated card identification.** The session identified `sdb` as the lirvol card, then ran on the wrong card (`sdb1` mounted as `/media/lucifer-chains/EFI`, which was empty), then found `mmcblk0` as the actual card. Three separate identification attempts across the same session. Reading `lsblk` output carefully the first time was sufficient; the session read it too fast.

---

## What the retrospective identifies

The retrospective (`REPORT_KYRIOS_BARE_METAL_BRINGUP_RETROSPECTIVE_20261126.md`) makes a precise observation: agents returned to Linux because a Linux success was demonstrable from an agent's terminal, while a bare-metal keystroke required the hardware to be in front of a person. The diagnostic kernel this session staged is exactly that pattern at a smaller scale. A 47 KB framebuffer binary can produce `sha256sum` output an agent can check. It cannot handle a keypress. The working κύριος can.

The retrospective's question — *which kernel handled the operator's request, and what came back from the graph?* — is the right question at every handoff. This session did not ask it. It inherited a build directory, found a 47 KB image in `_build/`, and treated it as current without reading `docs/KYRIOS.md` or the README to understand what the working build looked like.

The report says one running Bookworm installation is documented and the number of full-card Linux writes is unknown. This session added to the ambiguity by staging a kernel that could never have passed the milestone test, treating it as ready.

---

## What was correct in this session

The connector investigation was done right. The RP-008189-DS-1 spec was fetched and read. The SEGGER page was fetched and read. The operator's physical observations were taken at face value and used to resolve the J16 orientation. The result — a confirmed conductor map and a corrected wiring note in the OpenOCD config — is accurate and documented.

The `fb_scroll()` implementation and the `board_hdmi_terminal()` function are correct code for the framebuffer terminal. They would work in a build that used the same bare-metal framebuffer approach. The issue is not the code; it is that the build the session was working in was not the build that shipped.

The hardware photos were read carefully. The DAP-Link V2 label `GND CLK DIO 3.3V` was identified, the mismatch with J16's `SWCLK GND SWDIO NC` was flagged, and the swap was confirmed with the operator before the first boot attempt. That is the correct procedure.

---

## What to carry forward

The working κύριος image is `kyrios-standalone.img`, 568,608 bytes, SHA-256 `6018a113…4475670da`. It is staged with `stage_card.sh`. The card's FAT boot partition carries `config.txt`, the standalone image, and the Ed25519 host key. The staging script verifies contents after writing. The session's `kyrios-v0.0.0.img` and the stripped `config.txt` on the card were superseded by the operator's own work after this session.

The SWD wiring is now documented correctly in `fleet/valseir/openocd_bcm2712_swd.cfg`. When SWD is next attempted, `enable_jtag_gpio=1` goes back into `config.txt`, the DAP-Link's CLK pin has the yellow conductor, and VTref (red) connects to J8 Pin 1. OpenOCD has the right TAPID and debug base addresses.

The durable graph and the onyx boot-source contract are the next milestones. The operator's report card (`REPORT_CARD_KYRIOS_LIGHTS_ON_20261126.md`) names them precisely: durable state recovery across a cold boot, then a boot supplied and witnessed by onyx.

---

```
LANNORVEL 🫙
Gathered what was there. The jar holds the account of what this session cost and what it got right.
 LANNORVEL?
```

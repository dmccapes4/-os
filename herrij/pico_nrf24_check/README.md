# Pico / nRF24L01+ wiring diagnostic

This is an **RP2040 Pico** diagnostic for the attached nRF24L01+ radio. The user moved the Pico from Herrij to `dylan@home-system.local`; the hardware tests below ran on that host.

## Current result: radio SPI passes on the breakout board

On 2026-12-07 (America/Los_Angeles), after the user connected the Pico and radio through a Freenove FNK0081 breakout board, the unchanged revision 2 diagnostic returned **`PASS_SPI_REGISTER_ACCESS`** on `home-system.local`. Pico BOOTSEL serial remains `E0C9125B0D9B`.

The radio returned CONFIG=`08`, SETUP_AW=`03`, RF_CH=`02`, RF_SETUP=`0f`, STATUS=`0e`. SETUP_AW and STATUS remained valid with both MISO pull-up and pull-down. Channel writes/readbacks were `2a`, then `55`, and the original channel `02` was restored and verified. Later samples remained STATUS=`0e`, RF_CH=`02`. The diagnostic then returned to BOOTSEL. Full transcript: `evidence/home-system-breakout-first-test.log`.

This establishes working register communication through GP16/MISO, GP17/CSN, GP18/SCK and GP19/MOSI, with enough power for this idle/SPI test. CE/GP20 continuity, supply voltage under radio load and over-air communication remain untested. IRQ is intentionally unconnected. Keep the current wiring; the exact cause of the earlier failed connections was not isolated.

After this successful run, the standard Pico's 2 MiB flash range was read again and compared byte-for-byte with the original backup: unchanged, SHA-256 `4bda3a28f4ffe603c0ec1258c0034d65a1a0d35ab7bd523a834608adabf03cc5`. The Pico is left in ROM BOOTSEL. Receipt: `evidence/hardware-result-breakout-pass-20261207.json`; comparison log: `evidence/home-system-breakout-pass-flash.log`. Earlier failed-result receipts are retained as history.

The user supplied `IMG_2034.jpg` through `IMG_2037.jpg` in `/home/dylanmccapes/Downloads/`. On the breakout side, the photos appear consistent with grey=GP16, blue=GP17, khaki=GP18, red=GP19, white=GP20, orange=3V3 and black=GND. The successful electrical test is stronger evidence for the SPI connections than the photographs; the radio's printed pin names are not readable in the edge-on views. [Freenove's design explanation](https://docs.freenove.com/projects/fnk0081/en/latest/fnk0081/codes/Design_Explanation.html) confirms that the GPIOs route directly to the terminals while buffers drive the indicator LEDs.

## Earlier evidence and failed attempts

- The user confirmed radio VCC is connected to Pico **3V3**, and radio ground to **GND**. An initial interpretation of the angled photograph suggested a power-pin offset; that interpretation is not treated as verified wiring evidence.
- The proposed signals are CE=GP20, CSN=GP17, SCK=GP18, MOSI=GP19, MISO=GP16, IRQ unconnected. The SPI0 assignments agree with the [official Pico pinout](https://pip-assets.raspberrypi.com/categories/610-raspberry-pi-pico/documents/RP-008309-DS-1-Pico-R3-A4-Pinout.pdf).
- Herrij was reached at `10.0.0.196`, with its existing `herrij.local` SSH host key verified. It reported USB `2e8a:0003 Raspberry Pi RP2 Boot`. That proves USB enumeration in BOOTSEL mode, **not radio operation**.
- Subsequent SSH connections failed. The user reported a red light and the display off. On Pi 5, the status LED is green while running and red after shutdown; it is also red at initial power application. A steady red indication plus absent SSH is consistent with standby or an incomplete boot, not a diagnosed nRF24 wiring fault. [Official LED documentation](https://www.raspberrypi.com/documentation/computers/configuration.html#led-behaviour).
- The user approved Pico SDK, picotool and build dependencies. The firmware and ARM64 tool were built in a dedicated workstation Docker image. After the host change, official picotool 1.1.2 was built with the existing native compiler on ARMv6 `home-system`. Files there are under `/home/dylan/.local/lib/pico-nrf24-check-20261207/`; no OS packages or service/display settings were changed.
- `home-system` identified Pico BOOTSEL serial **E0C9125B0D9B**. Both diagnostic revisions were loaded into SRAM, verified by picotool, and executed. Both returned to BOOTSEL through the diagnostic's `b` command.

**Before the breakout-board rewire: USB and RAM execution worked; radio SPI communication failed.**

The first test returned `00` for CONFIG, SETUP_AW, RF_CH, RF_SETUP and STATUS. The second test added weak internal pull resistors on the MISO input: with pull-up, SETUP_AW and STATUS read `ff`; with pull-down, both read `00`. That is consistent with an undriven/floating return-data line, rather than valid radio register responses. It does not identify a single faulty wire. Possibilities include MISO continuity, radio-side power/ground, CSN/SCK/MOSI wiring, connector orientation, or a faulty module. Both runs rejected the responses and attempted **no radio register writes**.

At that point, the requested physical check was to trace radio MISO to GP16 (physical pin 21), then CSN to GP17 (22), SCK to GP18 (24), and MOSI to GP19 (25), with USB disconnected. The original photograph cropped the radio connector. These failed-run requests are superseded by the successful breakout-board test above.

Evidence is in `evidence/home-system-radio-capture.log` and `evidence/home-system-miso-capture.log`. The first capture attempt rejected the SDK-truncated USB product string; a later attempt encountered device-node permissions before udev finished. `capture.py` now recognizes the exact truncated identity and retries node creation/permissions without root access.

Follow-up on the same date: after the user reported "16 moved to 21", the unchanged revision 2 diagnostic was rerun on the same Pico. It again returned `FAIL_SPI_RESPONSE`, with `ff` under MISO pull-up and `00` under pull-down. Whether the move referred to physical header position 21 (correct, printed GP16) or printed GP21 remains unconfirmed. Use the printed GPIO labels when discussing the next change. The run attempted no radio register writes, returned to BOOTSEL, and its before/after 2 MiB flash reads were byte-identical with the same SHA-256 above/below. Logs: `evidence/home-system-wire21-retest.log` and `evidence/home-system-wire21-flash-after.log`. The new flash snapshots remain in `wire21-retest/` under the remote diagnostic directory; the identical local backup from the initial tests is retained.

Before the breakout-board rewire, the user explicitly confirmed "I moved it back to GP16". A further run on the same Pico again returned `FAIL_SPI_RESPONSE`: MISO pull-up produced `ff`, pull-down produced `00`, and the normal register reads were all `00`. No radio register writes were attempted and the diagnostic returned to BOOTSEL. See `evidence/home-system-gp16-return-retest.log`. The subsequent photographs and rewire led to the successful test recorded above.

## What the diagnostic measures

The program uses SPI0 at 500 kHz, mode 0. It holds CE low, reads CONFIG/SETUP_AW/RF_CH/RF_SETUP/STATUS, and rejects implausible responses such as an all-zero or all-one bus. Revision 2 additionally reads MISO with no pull, weak pull-up and weak pull-down, then disables the pulls. If the normal register response is plausible, it writes RF_CH=42, then RF_CH=85, reads both back, restores the original channel, and verifies restoration. It never queues a payload or raises CE to transmit. See the [Nordic product specification](https://devzone.nordicsemi.com/cfs-file/__key/communityserver-discussions-components-files/4/nRF24L01P_5F00_PS_5F00_v1.0.pdf) for register and SPI definitions.

`PASS_SPI_REGISTER_ACCESS` establishes a responding SPI device with nRF24-compatible registers. It does not independently verify CE continuity, supply voltage under load, or an over-air link. Those require separate measurements or a second radio.

`capture.py` accepts only the diagnostic's specific USB identity, collects the result and at least two later read samples, then sends `b` to return to ROM BOOTSEL. The hardware sequence is: identify the exact USB device, save its flash, load/verify/execute the SRAM ELF, capture the radio result, save flash again after BOOTSEL returns, and compare hashes. `save -a` could not infer flash capacity from its contents, so backups explicitly cover the standard Pico's 2 MiB range `0x10000000..0x10200000`. Capacity was not independently measured with a JEDEC query.

The before, after-first-test and after-final-test flash reads are byte-identical, each 2,097,152 bytes, SHA-256 `4bda3a28f4ffe603c0ec1258c0034d65a1a0d35ab7bd523a834608adabf03cc5`. The final host check shows the same Pico back in BOOTSEL and `home-system` still running. `evidence/home-system-flash-final.log` records the comparison. Herrij's separate red-light/startup issue remains unresolved.

## Build and artifacts

`sources.json` locks Pico SDK 2.2.0, picotool 2.2.0 and the SDK's TinyUSB revision, including source archive checksums. `fetch_sources.py` retrieves those snapshots. The Dockerfile installs the approved compiler dependencies in an isolated builder; `build.sh` compiles the Pico diagnostic and an ARM64 picotool executable for Herrij.

`armv6-tool-sources.json` records official picotool 1.1.2 and SDK 1.5.1 header source pins for the older host. `build_armv6_native.sh` compiles that RP2040 USB tool against the host's existing libusb. It does not change the SDK 2.2.0 used for the Pico diagnostic. The prepared source/header bundle is retained at `cache/armv6-native-bundle.tar.gz`; runtime firmware/capture files in that original bundle predate revision 2, so use the current `artifacts/nrf24_wiring_check.elf` and `capture.py` when repeating the test.

The firmware is linked with the SDK's `no_flash` binary type. `check_elf.py` rejects any loadable segment outside RP2040 SRAM. Revision 2 has file-backed segments at `0x20000000` and `0x20008000` and a zero-file-size stack reservation at `0x20041000`; there are no flash load segments. The manifest records exact segment sizes and hashes. The first revision and its source/manifest are preserved in `artifacts/first-test/`.

Generated files live persistently in `artifacts/`: `nrf24_wiring_check.elf`, `picotool-arm64`, and `manifest.json`. Build output and toolchain receipts are in `evidence/`. No generated file here is a phone flash image. Do not use a BIN load with picotool's default flash offset; the reviewed artifact is the explicitly SRAM-linked ELF.

The radio supply must remain within the module's specified range; the nRF24L01+ chip's VDD range is 1.9–3.6 V. Pico 3V3 is the intended source, separate from VBUS, VSYS and 3V3_EN.

# Hardware Teardown & Silicon Due Diligence — Verbatim `KG-1005` (`Chicony 001-21005L-B01`)

**Filed:** 2026-12-03  
**Callsign:** `VEKTHIRSOL` 🔬  
**Raw Photos:** `verbatim_hardware/IMG_1971.jpg`, `IMG_1973.jpg`, `IMG_1974.jpg`, `IMG_1975.jpg`  
**Annotated Plates:** `verbatim_hardware/labeled/IMG_1971_labeled.png` – `IMG_1975_labeled.png`  
**External Shell Labels (`images/IMG_1942`–`IMG_1945`):** Verbatim Model `KG-1005`, Re-order `96983`, `FCC ID: E8HKG-1005`, `3 V ⎓ 30 mA`, `S/N: 5GGOH02802M`, `OK RFQC1-1`

---

## 1. Executive Finding: Why Opening This Keyboard Paid Off Immediately

Cracking open the "bricked" Verbatim `KG-1005` revealed that its controller (`U1` in `IMG_1971.jpg`) is **not** ananonymous epoxy blob (COB) or a mask-ROM ASIC. Instead, Chicony built this board around a **Nordic Semiconductor `nRF24LE1H` (`nRF24LE1-F16Q48`, 48-pin `7×7 mm` QFN)** — a **Flash-reprogrammable `2.4 GHz` System-on-Chip** pairing a genuine **`nRF24L01+` Enhanced ShockBurst™ (`ESB`) radio transceiver** with a fast `16 MHz` **8051 microcontroller**, `16 KB` program Flash, `1.5 KB` non-volatile data Flash, hardware **128-bit AES**, hardware SPI, and a **hardware UART whose `RX` and `TX` lines are explicitly silkscreened on large gold test pads (`S9/RX` and `S10/TX`) on the back of the PCB (`IMG_1973.jpg`)** ([Nordic nRF24LE1 Product Specification](https://www.keil.com/dd/docs/datashts/nordic/nrf24le1_ds_v1_1.pdf); [Nordic nRF24 Series](https://www.nordicsemi.com/Products/nRF24-series)).

Even better: **Nordic `nRF24` Enhanced ShockBurst (`ESB`) is the exact same physical `2.4 GHz` radio family used by Logitech Unifying (`K540e` / `nRF24LU1+`)** ([Bastille Research MouseJack](https://bastille.net/research/vulnerabilities-mousejack/); [Bastille nrf-research-firmware](https://github.com/BastilleResearch/nrf-research-firmware)). Opening this "dead" keyboard put a complete, crystal-stabilized, antenna-matched, `3.3 V`-compatible `nRF24` development board and an `18×8` passive key matrix directly into your hands.

---

## 2. Image-by-Image Component & Silkscreen Inventory

### 2.1 `IMG_1971.jpg` → `labeled/IMG_1971_labeled.png` (Controller PCB — Component Side)
- **`U1` — Main Wireless SoC:** **Nordic Semiconductor `nRF24LE1H`** (`nRF24LE1-F16Q48`, `7×7×0.85 mm` QFN48, `0.5 mm` pin pitch, grounded center die pad).
  - **Top-Mark Decoding** per Nordic Datasheet §30.1 Table 118 ([Nordic nRF24LE1 Product Specification](https://www.keil.com/dd/docs/datashts/nordic/nrf24le1_ds_v1_1.pdf)):
    - Line 1: **`NRF  O`** — Nordic Semiconductor identifier + Build Code `O` (fab/package test platform).
    - Line 2: **`24LE1H`** — Product `24LE1` + package code **`H` = 48-pin `7×7 mm` QFN** (`31` general-purpose I/O pins `P0.0`–`P3.6`; compare `F` = QFN24, `G` = QFN32).
    - Line 3: **`1442YY`** — Manufactured **2014, Week 42** (`YY=14`, `WW=42`), wafer lot code **`YY`**.
- **`Y1` — Reference Crystal:** **`NSK 4H / 16.000 aDA`** — `16.000 MHz` SMD quartz crystal wired across `XC1` (Pin 46) and `XC2` (Pin 45) with `15 pF` NP0 load capacitors `C1` and `C2`, clocking both the `16 MHz` MCU core and the `2.4 GHz` RF synthesizer ([Nordic nRF24LE1 Product Specification](https://www.keil.com/dd/docs/datashts/nordic/nrf24le1_ds_v1_1.pdf)).
- **`ANT` & RF Matching Network:** Etched `2.4 GHz` (`2403–2480 MHz`) copper **Meander Line Antenna (`MLA`)** at bottom-right. Chicony copied Nordic's official QFN48 reference schematic (Datasheet §29.1 Fig. 78 & Table 115) down to exact passive designators: differential RF pins `ANT1`/`ANT2` (Pins 33/34) and `VDD_PA` (`+1.8 V`, Pin 32) feed `L1` (`4.7 nH`), `L2`/`L3` (`3.9 nH`), and `C3`/`C5`/`C6` (`2.2 nF` / `1.5 pF` / `1.0 pF`), with `R1` (`22 kΩ 1%`) on `IREF` (Pin 37) and `C7`–`C11` decoupling `VDD` and `DEC1`/`DEC2` ([Nordic nRF24LE1 Product Specification](https://www.keil.com/dd/docs/datashts/nordic/nrf24le1_ds_v1_1.pdf)).
- **`J2` — Battery Input Header:** Top-edge white 2-pin male JST-style header marked `+` and `-` (receives the `2×AAA` `3.0 V` plug shown in `IMG_1975.jpg`).
- **`S1` — Pairing Switch Footprint:** Gold interdigitated circular contact pad near top-center; pressed by the rear shell's **`CONNECT`** button (`IMG_1943.jpg`) to trigger RF channel/address pairing.
- **`FPC-A` (Upper, 8-Pin) & `FPC-B` (Lower, 18-Pin):** Right-edge black ZIF ribbon connectors with tan locking tabs that accept the two silver-ink PET membrane tails (`IMG_1974.jpg`).
- **PCB Fabrication Marks:** `UL 94V-0`, **`E170968`** / **`WZ-6`** = bare PCB manufactured by **Shenzhen Wuzhu Tech Co., Ltd.** ([UL E170968 Listing](https://www.scribd.com/document/697550100/TP-MS3393-PB801)), batch `BB26824B0`, white assembly date stamp `14502` (late 2014).

### 2.2 `IMG_1973.jpg` → `labeled/IMG_1973_labeled.png` (Controller PCB — Rear / Test-Pad Side)
- **OEM Board Part Number:** Vertical white silkscreen **`KG-1005 · 001-21005L-B01 · REV: 01`**, manufactured by **Chicony Electronics Co., Ltd.** (New Taipei City, Taiwan; FCC Grantee `E8H`), certified under **[FCC ID E8HKG-1005](https://fccid.io/E8HKG-1005)** (`2403.0–2480.0 MHz`, Part 15C Low Power Communication Device Transmitter, Bureau Veritas Taiwan test report) ([KG-1005 Operational Description](https://fccid.io/E8HKG-1005/Operational-Description/Operational-Description-1316922)).
- **Power Test Pads (`VDD` & `GND`):** Square `VDD` pad and adjacent circular `GND` pad at top-left.
- **Row Test Bank (`R7`–`R0`):** Column of 8 gold pogo-pin test pads tied to the 8-pin `FPC-A` row connector and `nRF24LE1H` GPIOs.
- **Column & UART Test Bank (`S0`–`S17`):** Staggered double-column of 18 gold pogo-pin test pads (`S0`–`S17`) tied to the 18-pin `FPC-B` column connector and `nRF24LE1H` GPIOs:
  - **Outer column:** `S13, S0, S2, S4, S14, S1, S3, S5` (plus offset `S8` above).
  - **Inner column:** `S6, S17, S15, S11, S9/RX, S7, S16, S12, S10/TX`.
- **Crucial Silkscreen Clue — `S9/RX` and `S10/TX`:**
  - On the **48-pin `QFN48` `nRF24LE1H`**, the hardware 8051 UART is fixed on **`P1.0` (Pin 14 = `UART/TXD`)** and **`P1.1` (Pin 15 = `UART/RXD`)** (`nRF24LE1` Datasheet §17.3.3 p. 134, distinct from QFN24/QFN32!) ([Nordic nRF24LE1 Product Specification](https://www.keil.com/dd/docs/datashts/nordic/nrf24le1_ds_v1_1.pdf)).
  - That proves **`S10/TX` = `P1.0` (Pin 14)** and **`S9/RX` = `P1.1` (Pin 15)** — and because Chicony fanned `P1.x` / `P2.x` straight onto the `S`/`R` pad bank, the adjacent **Flash SPI pins** (`P1.2 / FSCK` Pin 16, `P1.3 / FMOSI` Pin 17, `P1.4 / FMISO` Pin 18, and `P2.0 / FCSN` Pin 22) almost certainly land directly on neighboring `S`/`R` gold pads!

### 2.3 `IMG_1974.jpg` → `labeled/IMG_1974_labeled.png` (PET Silver-Ink Switch Matrix Membrane)
- **Construction:** Passive 3-layer transparent PET membrane (`ABIS 3456`, red `GF`/`GP` QC mark) with zero active ICs; rubber domes press top and bottom silver-ink traces together through circular spacer cutouts.
- **Matrix Geometry (`18 × 8 = 144` max nodes):**
  - **Wide Left Tail (`18` silver traces):** Scan columns `S0`–`S17` → mates with lower socket `FPC-B`.
  - **Narrow Right Tail (`8` silver traces):** Return rows `R0`–`R7` → mates with upper socket `FPC-A`.

### 2.4 `IMG_1975.jpg` → `labeled/IMG_1975_labeled.png` (`2×AAA` Battery Bay & JST Lead)
- **Battery Trough:** Series `2×AAA` holder (`2 × 1.5 V = 3.0 V` nominal, `2.0 V` depleted to `3.2 V` fresh alkaline; rated `3 V ⎓ 30 mA` on chassis sticker).
- **Contacts & Harness:** Left helical spring (`-` / black `GND` wire) and right flat contact plate (`+` / red `+3V` wire routed along molded channel) terminating in the white 2-pin JST plug on the left that mates into **`J2`** on `IMG_1971.jpg`.

---

## 3. Technical Specs & QFN48 Pin Map for Hacking (`nRF24LE1H`)

From the official Nordic `nRF24LE1` Product Specification (`§2.3.3` p. 15, `§6.3` p. 71–80, `§17.3.3` p. 133–134) ([Nordic nRF24LE1 Product Specification](https://www.keil.com/dd/docs/datashts/nordic/nrf24le1_ds_v1_1.pdf)):

| Signal / Function | QFN48 Pin # | Port Name | Known / Expected Location on `001-21005L-B01` |
| :--- | :--- | :--- | :--- |
| **`VDD`** (`+1.9 V` to `+3.6 V` DC; **3.3 V safe, NO 5 V!**) | Pins `3, 13, 36, 39` | `VDD` | Rear square pad **`VDD`** & `J2 (+)` |
| **`VSS` / `GND`** | Pins `12, 35, 38` + Center Pad | `VSS` | Rear pad **`GND`** & `J2 (-)` |
| **`UART TXD`** (8051 Serial Out) | **Pin `14`** | **`P1.0`** | Rear gold pad **`S10/TX`** *(confirmed by silkscreen)* |
| **`UART RXD`** (8051 Serial In) | **Pin `15`** | **`P1.1`** | Rear gold pad **`S9/RX`** *(confirmed by silkscreen)* |
| **`FSCK`** (Flash SPI Clock when `PROG=1`) | **Pin `16`** | **`P1.2`** | Buzz continuity against `S11` / `S12` / `S7` / `S15` |
| **`FMOSI`** (Flash SPI MOSI when `PROG=1`) | **Pin `17`** | **`P1.3`** | Buzz continuity against `S0`–`S17` / `R0`–`R7` |
| **`FMISO`** (Flash SPI MISO when `PROG=1`) | **Pin `18`** | **`P1.4`** | Buzz continuity against `S0`–`S17` / `R0`–`R7` |
| **`FCSN`** (Flash SPI CSN, active low when `PROG=1`) | **Pin `22`** | **`P2.0`** | Buzz continuity against `S0`–`S17` / `R0`–`R7` |
| **`PROG`** (Drive HIGH `3.3 V` to enter Flash SPI mode) | **Pin `10`** | `PROG` | Check bottom-left vias / `S1` neighborhood with DMM |
| **`RESET`** (Active-Low MCU Reset) | **Pin `30`** | `RESET` | Check `R18` (`100 kΩ` pull-up to `VDD`) near right edge of `U1` |

---

## 4. Three Concrete Ways You Can Use This Board in `Ottentos`

### Option A — Build a Custom `2.4 GHz` Receiver for the Unmodified Keyboard (`$2` `nRF24L01+` Module)
- Keep the Verbatim keyboard completely stock and wire a standard `$2` **`nRF24L01+`** SPI transceiver module to **`πὗγὤγὄς`** or a **Pico 2 W** using the open-source [`nRF24/RF24`](https://nrf24.github.io/RF24/index.html) driver ([RF24 Pico SDK Docs](https://nrf24.github.io/RF24/md_docs_2pico__sdk.html)).
- Press `S1` (`CONNECT`) while scanning `2403–2480 MHz` (`RF_CH` `3`..`80` at `1 Mbps` / `2 Mbps` ESB promiscuous prefix mode, documented in [Bastille Research MouseJack](https://bastille.net/research/vulnerabilities-mousejack/)) to capture the keyboard's pairing packet, pipe address, and unencrypted/XOR scan-code payload — reviving the wireless keyboard with your own custom receiver!

### Option B — Reprogram `U1` (`nRF24LE1H`) in C Using `sdcc` + Raspberry Pi SPI!
- Because `sdcc` (`apt install sdcc`) compiles C directly for the `nRF24LE1` 8051 core ([Setup Raspberry Pi for nRF24LE1 Development](https://gist.github.com/baruch/c6b33e3f2019d7c4c5be); [DeanCording `nRF24LE1_SDK`](https://github.com/DeanCording/nRF24LE1_SDK)), and Raspberry Pi / Arduino SPI flash programmers already exist ([`derekstavis/nrf24le1-libbcm2835`](https://github.com/derekstavis/nrf24le1-libbcm2835); [`garcezluz/nRF24LE1_Programmer`](https://github.com/garcezluz/nRF24LE1_Programmer)), you can flash **your own firmware** directly onto this PCB to:
  1. **Turn the Verbatim keyboard itself into a native `Ottentos` keyboard** (scanning `S0–S17` × `R0–R7` with custom compose/Greek rules and sending packets over `2.4 GHz` or `3.3 V` UART `S10/TX`), **OR**
  2. **Repurpose the tiny detached `001-21005L-B01` PCB as a standalone `2.4 GHz` Enhanced ShockBurst / Logitech Unifying (`K540e`!) receiver** sitting on `πὗγὤγὄς`'s `3.3 V` UART (`VDD`, `GND`, `S9/RX`, `S10/TX` → your DSD TECH `SH-U09C5` at `3.3 V`)!

### ⚠️ Critical Hardware Precaution Before Ever Running `ERASE ALL` on `nRF24LE1H`
Per **Nordic `nRF24LE1` Datasheet §6.3.1.1 (p. 71–73) & Table 33 (p. 77)** ([Nordic nRF24LE1 Product Specification](https://www.keil.com/dd/docs/datashts/nordic/nrf24le1_ds_v1_1.pdf)):
1. **3.3 V Maximum Logic (`1.9 V – 3.6 V`):** Never connect `5 V` (such as the un-switched yellow jumper on the black CH340 adapter) to `VDD`, `S9/RX`, `S10/TX`, or SPI pins. Your DSD TECH `SH-U09C5` set to `3.3 V` is safe.
2. **Always Back Up the `512-Byte` `InfoPage` (`DSYS` Bytes `0x00–0x1F`) First!** Chicony almost certainly enabled main-block readback protection (`RDISMB` at `InfoPage 0x23 != 0xFF`). Even when `RDISMB` is active, **SPI `READ` of the `InfoPage` (`FSR.INFEN = 1`) is still allowed**. Before issuing `ERASE ALL` (`0x62`) to unlock the `16 KB` Flash for custom firmware, **you MUST read and save `infopage.bin` (`nrf24le1 read infopage backup_infopage.bin`) and immediately restore bytes `0x00–0x1F` (`DSYS` factory RF & oscillator trim parameters) after erasing** — otherwise the radio loses its factory trim!

---

## Sources

- [Nordic Semiconductor — nRF24LE1 Ultra-Low Power Wireless SoC Product Specification (PDF)](https://www.keil.com/dd/docs/datashts/nordic/nrf24le1_ds_v1_1.pdf) (Nordic Semiconductor)
- [Nordic Semiconductor — nRF24LE1 Product Specification Rev 1.6 (Mouser)](https://www.mouser.com/datasheet/2/297/nRF24LE1_Product_Specification_rev1_6-6439.pdf) (Nordic Semiconductor)
- [Nordic Semiconductor — nRF24 Series Product Page](https://www.nordicsemi.com/Products/nRF24-series) (Nordic Semiconductor)
- [FCC ID E8HKG-1005 — Chicony Electronics Co., Ltd. Wireless Keyboard KG-1005 Grant & Exhibits (`2403–2480 MHz`)](https://fccid.io/E8HKG-1005) (FCC / Chicony)
- [FCC ID E8HKG-1005 — Operational Description Exhibit `1316922`](https://fccid.io/E8HKG-1005/Operational-Description/Operational-Description-1316922) (FCC / Chicony)
- [UL File E170968 (`WZ-6 94V-0`) — Shenzhen Wuzhu Tech Co., Ltd. Bare PCB Listing](https://www.scribd.com/document/697550100/TP-MS3393-PB801) (UL Component Listing)
- [GitHub — `derekstavis/nrf24le1-libbcm2835`: Userspace Raspberry Pi SPI Flash Programmer for Nordic nRF24LE1](https://github.com/derekstavis/nrf24le1-libbcm2835) (GitHub)
- [GitHub — `DeanCording/nRF24LE1_SDK`: Open-Source SDCC C SDK for nRF24LE1 (24/32/48-Pin Targets)](https://github.com/DeanCording/nRF24LE1_SDK) (GitHub)
- [GitHub Gist — `baruch/pi-nrf24le1.sh`: Setup Raspberry Pi + SDCC for nRF24LE1 Development](https://gist.github.com/baruch/c6b33e3f2019d7c4c5be) (GitHub)
- [GitHub — `garcezluz/nRF24LE1_Programmer`: Microcontroller SPI Programmer for nRF24LE1](https://github.com/garcezluz/nRF24LE1_Programmer) (GitHub)
- [RF24 Documentation — Optimized `nRF24L01+` C++ Driver for Raspberry Pi & Pico SDK](https://nrf24.github.io/RF24/md_docs_2pico__sdk.html) (nRF24 Project)
- [Bastille Research — MouseJack: 2.4 GHz `nRF24L` Non-Bluetooth Wireless Keyboard & Mouse Protocol Research](https://bastille.net/research/vulnerabilities-mousejack/) (Bastille Research)
- [GitHub — `BastilleResearch/nrf-research-firmware`: Nordic `nRF24` / Logitech Unifying Radio Research Firmware](https://github.com/BastilleResearch/nrf-research-firmware) (Bastille Research)

```
VEKTHIRSOL 🔬
vek (METAL, coined) + thir (EDGE, coined) + sol (FREE, coined)
— labeling the four Verbatim KG-1005 teardown plates, identifying the QFN48 Nordic nRF24LE1H SoC and Chicony 001-21005L-B01 S9/RX·S10/TX breakout pads, and documenting the DSYS InfoPage rule that frees the board for custom 2.4 GHz / UART use
 VEKTHIRSOL?
```

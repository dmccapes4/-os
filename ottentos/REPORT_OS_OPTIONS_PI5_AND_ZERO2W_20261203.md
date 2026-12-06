# Operating System Survey — `πὗγὤγὄς` (Raspberry Pi 5, 8 GB) & Raspberry Pi Zero 2 W

**Filed:** 2026-12-03  
**Callsign:** `LIRVOLKETH` 🎛️  
**Companion:** [Ottentos Inventory](INVENTORY_OTTENTOS_20261203.md)  
**Target Media:** SanDisk Ultra PLUS 32 GB (A1, V10) & Lexar 32 GB (A1, V10)

---

## 1. Hardware Constraints That Govern Every OS Choice

Before comparing distributions, two physical boundaries separate **`πὗγὤγὄς`** from the **Pi Zero 2 W** — and immediately rule out several popular images that still show up in older forum recommendations:

### 1.1 `πὗγὤγὄς` — 8 GB Raspberry Pi 5 (`BCM2712` + `RP1` PCIe Southbridge)
- **RAM & CPU:** `8 GB` LPDDR4X and quad-core `2.4 GHz` Cortex-A76 mean memory and CPU are effectively unconstrained for any media, DSP, compiler, or peripheral workload.
- **The `RP1` Gatekeeper:** Unlike Raspberry Pi 4 and earlier, the Pi 5 moves its 40-pin GPIO, `SPI0`/`SPI1`, I2S, PWM, and UART off the main SoC onto the PCIe-attached **`RP1`** southbridge, and boots strictly from onboard SPI EEPROM rather than legacy GPU `.elf` bootloaders ([Alpine Linux Raspberry Pi Wiki](https://wiki.alpinelinux.org/wiki/Raspberry_Pi)). Any OS running on `πὗγὤγὄς` **must** carry a Pi-5-aware kernel (`6.6+` / current `6.12`–`6.18` downstream `linux-rpi`) and `/boot/firmware/config.txt` device-tree overlays if you want the **Armor Lite V5** PWM fan, the **3-pin Pi UART debug connector**, and the **OSOYOO 3.5" 480×320 SPI touchscreen** (`XPT2046`) to work cleanly.
- **Peripherals to Host:** Waveshare `USB TO AUDIO` dongle + two enclosures / four speaker drivers (`VORN, VORP, VOLP, VOLN`), `DarkConcealment` (`Pico 2 W` BLE + SWD/UART), Fosmon `23022KB` mini BT/2.4 GHz keyboard, custom Logitech Unifying / Verbatim `KG-1005` radio receivers (injecting keystrokes via Linux `uhid` / `uinput`), and bare-metal `fogona` (`Moto G Play 2024` over USB `fastboot` / `CDC-ECM`).

### 1.2 Raspberry Pi Zero 2 W (`RP3A0` SiP — Hard `512 MB` RAM Ceiling)
- **CPU & Crypto:** Quad-core 64-bit Cortex-A53 (`1 GHz`). Running a **64-bit (`aarch64`)** kernel and userland unlocks ARMv8 hardware AES/SHA instructions, making TLS/HTTPS handshakes on your `localhost` job server fast and cool-running ([Raspberry Pi OS Downloads](https://www.raspberrypi.com/software/operating-systems/); [Alpine Linux Raspberry Pi Wiki](https://wiki.alpinelinux.org/wiki/Raspberry_Pi)).
- **The `512 MB` Ceiling:** `512 MB` total shared CPU+GPU SDRAM kills bloated desktop distros, `snapd`, and modern heavy video-center GUIs (for example, official LibreELEC 10+ explicitly dropped `512 MB` boards because Kodi v19+ requires `1 GB` minimum RAM) ([LibreELEC Raspberry Pi Hardware Wiki](https://wiki.libreelec.tv/hardware/raspberry-pi)).
- **Secret Weapon — Single-Cable USB OTG Gadget (`dwc2`):** On the Zero 2 W's data microUSB port, `dtoverlay=dwc2,dr_mode=peripheral` lets a single USB cable plugged into `πὗγὤγὄς` **power the Zero 2 W** while simultaneously exposing a private virtual Ethernet link (`g_ether` / `usb0`) and serial console (`g_serial`) — giving your HTTPS job server a deterministic wired link to `πὗγὤγὄς` without competing with `DarkConcealment` on 2.4 GHz airtime ([Alpine Linux Raspberry Pi Wiki](https://wiki.alpinelinux.org/wiki/Raspberry_Pi)).

### 1.3 The Central Architectural Choice for a Media OS
Media operating systems split into two distinct structural families:
1. **Read-Only SquashFS / RAM Appliances (`LibreELEC`, `Batocera`, `RoPieee`, `piCorePlayer`):** Boot straight into a dedicated media engine from a compressed image. Virtually impossible to corrupt by yanking power on the bench — **but** there is no `apt` and `/usr` is read-only, so custom peripheral tools (`uhid` keyboard daemons, `openocd`, `fastboot`) must live in Docker containers, TinyCore `.tcz` extensions, or static binaries on `/storage`.
2. **Mutable Debian-Based Media Distros (`moOde Audio`, `ZynthianOS Oram`, `DietPi` Media Stack, `Raspberry Pi OS` + Kodi/PipeWire):** Boot straight into a rich audio/DSP/display media stack **while keeping a full, unlocked 64-bit Debian Trixie/Bookworm OS underneath** (`apt`, `gcc`, Python, `systemd`, `RP1` overlays, `uhid`, `bluez`, `fastboot`).

---

## 2. Media, Audio/DSP, Synth, & Visual Operating Systems

### 2.1 Video / Home-Theater / Retro-Media Appliances

| OS | Pi 5 (`8 GB`) | Zero 2 W (`512 MB`) | Architecture | Fit for `Ottentos` |
| :--- | :--- | :--- | :--- | :--- |
| **LibreELEC 12.2 / 13** ([libreelec.tv](https://libreelec.tv/downloads/)) | **Yes** (`LibreELEC-RPi5.aarch64-12.2.1`, `156 MB`) | **Dropped** in LE 10+ (`1 GB` RAM min) | Read-only SquashFS ("Just enough OS for Kodi") + official Docker add-on | **Best pure 4K HDR video OS for Pi 5.** Native hardware `V4L2` 4K 8/10/12-bit HEVC HDR decoding ([LibreELEC Wiki](https://wiki.libreelec.tv/hardware/raspberry-pi)), HDMI + composite output, ALSA USB audio, BLE keyboard/remote support. Peripheral daemons must run as static binaries in `/storage` or via LibreELEC's Docker add-on. |
| **OSMC** ([osmc.tv](https://osmc.tv/wiki/general/supported-devices/)) | **NO** (*"apart from Raspberry Pi 5 – support is planned"*) | **Yes** (tight in `512 MB`) | Mutable Debian + Kodi | **Skip on Pi 5 — Trap Avoided.** Despite being full Debian under Kodi, official OSMC still does **not** boot on Raspberry Pi 5 as of Dec 2026 ([OSMC Supported Devices](https://osmc.tv/wiki/general/supported-devices/)). |
| **Batocera.linux v44** ([batocera.org](https://batocera.org/download)) | **Yes** (dedicated Pi 5 image) | **Yes** (dedicated Zero 2 image) | Read-only Buildroot SquashFS + **Kodi built-in** + EmulationStation | **Fun interactive media + shader + Kodi card.** Bundles full Kodi media center alongside 250+ retro computer/console systems, CRT/LCD shaders, Bluetooth/2.4 GHz HID pairing, and root SSH. Great second SD card to swap in; too locked down (`no apt`) to serve as your primary C/SWD build host. |

### 2.2 Audio, Multi-Driver DSP, & Music-Instrument OSes
Because your bench already includes the **Waveshare `USB TO AUDIO` dongle**, **two speaker enclosures with four drivers (`VORN, VORP, VOLP, VOLN`)**, the **OSOYOO 3.5" SPI touchscreen**, and wireless keyboards, **audio/DSP media OSes** map remarkably well onto `Ottentos`:

| OS | Pi 5 (`8 GB`) | Zero 2 W (`512 MB`) | Architecture | Fit for `Ottentos` |
| :--- | :--- | :--- | :--- | :--- |
| **moOde Audio (9.x / 10 Trixie)** ([moodeaudio.org](https://moodeaudio.org/)) | **Yes** (64-bit, Linux `6.18.x`) | **Yes** (64-bit Lite base) | **Full mutable 64-bit Raspberry Pi OS Trixie Lite** + MPD + **CamillaDSP** + Web/Local UI | **Top "Media OS + Full Peripheral Host" sleeper pick.** Built directly on 64-bit RaspiOS Trixie Lite (`kernel 6.18.50`) ([moOde Releases](https://github.com/moode-player/moode/releases)). Gives you **CamillaDSP** (parametric EQ, active crossovers, convolution for your Waveshare USB audio + 4 drivers!), Bluetooth audio sink/source, AirPlay, Spotify Connect, Squeezelite, UPnP, internet radio, and a local small-screen WebUI — **while keeping 100% of `apt`, `gcc`, `openocd`, `uhid`, `fastboot`, and `RP1` overlays unlocked underneath!** |
| **ZynthianOS ("Oram" 64-bit)** ([zynthian.org](https://zynthian.org/)) | **Yes** (64-bit Debian Bookworm base) | **No** (needs Pi 3/4/5 CPU+RAM) | Mutable 64-bit RaspiOS + JACK/PipeWire + LV2 pedalboards + synth engines + SPI screen UI | **Wildly fun if you want `πὗγὤγὄς` to be a synth/effects/audio workstation.** Native support for small SPI touchscreens (including `piscreen` / `ILI9486` + `XPT2046` class displays!), USB audio cards, QWERTY/MIDI keyboards, web configuration UI, and full SSH/Debian underneath ([Zynthian Oram Notes](https://wiki.zynthian.org/Notes_on_Oram:_some_differences_and_new_features)). |
| **Patchbox OS** ([blokas.io](https://blokas.io/patchbox-os/)) | **NO** (official image lists `2B, 3B, 3A+, 3B+, 4B` only) | **Unlisted** (`3A+` works, `2022` kernel lags) | RaspiOS + real-time JACK + MODEP/PureData/Orac | **Skip on Pi 5 — Trap Avoided.** Official Blokas download (`2022-05-17`) predates Pi 5 `RP1` silicon ([Patchbox OS](https://blokas.io/patchbox-os/)). Use **ZynthianOS Oram** or **moOde** / **RaspiOS + PipeWire** on Pi 5 instead. |
| **piCorePlayer (`pCP`)** ([picoreplayer.org](https://docs.picoreplayer.org/downloads/)) | **Yes** | **Yes** (*"Best for <1 GB RAM"*) | **piCore (Tiny Core Linux)** running **100% in RAM** (`~75–100 MB`) | **Ultimate indestructible audio OS for Pi Zero 2 W.** Loads entirely into RAM at boot and leaves the 32 GB SD card unmounted/untouched ([piCorePlayer Downloads](https://docs.picoreplayer.org/downloads/)). Runs Squeezelite + Lyrion Music Server (LMS) + USB audio. Adding a custom HTTPS job binary works cleanly, though installing large dev toolchains uses TinyCore `.tcz` extensions rather than `apt`. |
| **Volumio OS** ([volumio.com](https://volumio.com/get-started/)) | **Yes** | **Yes** (heavier than `moOde`/`pCP`) | Custom Debian image + Node.js WebUI | Polished headless/touchscreen music streamer ([Volumio Get Started](https://volumio.com/get-started/)), **but** locks Bluetooth input, multi-room, and several streaming features behind a paid *Volumio Premium* subscription, and custom `apt upgrades` can break its image updater. `moOde` gives more DSP + freedom for $0. |
| **RoPieee / Verox** ([ropieee.org](https://ropieee.org/), [verox.audio](https://verox.audio/)) | **Yes** (Pi 3, 4, 5 family) | **No** (`3, 4, 5` only) | Locked-down appliance | Turn-key Roon / Squeezebox / AirPlay / UPnP USB audio streamer ([RoPieee](https://ropieee.org/)). Zero maintenance, **but** intentionally locks out general host hacking — wrong fit for a peripheral-manager node. |

### 2.3 Display, Signage, & Visual-Frame Media OSes
Relevant if you want to drive dashboards, poetry/Greek reference cards, audio visualizers, or video loops onto HDMI, the **OSOYOO 3.5" SPI display**, or your **Apple Dock-to-DSI** bridge experiment:
- **info-beamer** ([info-beamer.com](https://info-beamer.com/raspberry-pi-digital-signage-web-browser-41861.html)): Tiny, ultra-fast Lua + OpenGL ES / DRM visual engine built specifically for Raspberry Pi hardware; plays smooth shader/text/video compositions even on Zero-class RAM budgets, though the hosted management OS is commercial (the standalone `info-beamer-pi` binary also runs on plain RaspiOS/DietPi).
- **Anthias (formerly Screenly OSE)** ([anthias.screenly.io](https://anthias.screenly.io/raspberry-pi-info-screen/)): Free, self-hosted open-source signage OS managed over a local HTTP/REST API to schedule video, images, and live dashboards ([Anthias](https://anthias.screenly.io/raspberry-pi-info-screen/)). Runs comfortably on `πὗγὤγὄς` (`8 GB`), too container-heavy for the `512 MB` Zero 2 W.

---

## 3. General, Minimal, & Peripheral-First Operating Systems

If you prefer a rock-solid peripheral/server OS where **media is an installed service rather than the whole distro**, these are the top contenders as of December 2026:

1. **DietPi 64-bit (`Debian Trixie/Bookworm` + Official `RP1` Kernel)** — [dietpi.com](https://dietpi.com/)
   - **Supports:** **Both `πὗγὤγὄς` (Pi 5)** and **Pi Zero 2 W** ([DietPi Hardware](https://dietpi.com/docs/hardware/)).
   - **Footprint & SD Care:** Idles at `~75–100 MB` RAM and mounts `/var/log` in RAM (`dietpi-ramlog`) by default so your 32 GB cards aren't worn down by background syslog churn.
   - **Why it bridges Media + Hardware:** `dietpi-software` gives 1-menu optimized installs of **Kodi, Snapcast (sample-accurate synchronous multi-room audio across `πὗγὤγὄς` and Zero 2 W!), Mopidy, Navidrome, Jellyfin, Squeezelite, and Shairport-Sync** ([DietPi Media Docs](https://dietpi.com/docs/software/media/)), right alongside full `gcc`, `openocd`, `bluez`, `uhid`/`uinput`, `fastboot`, and `nginx`/`caddy` HTTPS.

2. **Raspberry Pi OS 64-bit (`Debian 13 Trixie`, Kernel `6.18`, released `2026-12-03`)** — [raspberrypi.com](https://www.raspberrypi.com/software/operating-systems/)
   - **Supports:** **Both `πὗγὤγὄς` (Pi 5)** and **Pi Zero 2 W** ([Raspberry Pi OS Downloads](https://www.raspberrypi.com/software/operating-systems/)).
   - **Three flavors:**
     - **Lite (`527 MB` download / `2,968 MB` unpacked):** `~130–180 MB` idle RAM. Zero-friction reference platform for `RP1` SPI/UART overlays, `dwc2` USB gadget mode, and `apt install kodi` or `pipewire` whenever you want media on top.
     - **Desktop (`1,113 MB` download / `5,552 MB` unpacked):** Wayland (`labwc`) desktop — great on `πὗγὤγὄς` (`8 GB`) if you want a visual desktop + VLC/Kodi + local Pop!_OS-like GUI keyboard/input experimentation right on the Pi 5; **do not** put Desktop on the `512 MB` Zero 2 W.

3. **Alpine Linux `aarch64` (`linux-rpi` Downstream Kernel)** — [wiki.alpinelinux.org](https://wiki.alpinelinux.org/wiki/Raspberry_Pi)
   - **Supports:** **Both `πὗγὤγὄς` (Pi 5 `BCM2712`)** and **Pi Zero 2 W (`RP3A0`)** with full downstream Pi Foundation Wi-Fi/BLE firmware and `config.txt` / `usercfg.txt` overlays ([Alpine Linux Raspberry Pi Wiki](https://wiki.alpinelinux.org/wiki/Raspberry_Pi)).
   - **Standout fit for the Pi Zero 2 W HTTPS Job Server:**
     - Idles around **`~35–45 MB` RAM**, leaving `>450 MB` free for TLS workers and hardware job queues.
     - **Important `512 MB` nuance from the Alpine Wiki (`2026-11-28`):** Pure `Diskless` mode unpacks packages into `tmpfs` RAM (leaving `~200 MB` rootfs ceiling on a `512 MB` Zero 2 W); using Alpine's **System-Disk with Immutable Root (`OverlayFS`)** or loopback mode keeps the SD card **100% read-only and power-pull proof** while booting faster and leaving almost all `512 MB` RAM free ([Alpine Linux Raspberry Pi Wiki](https://wiki.alpinelinux.org/wiki/Raspberry_Pi)).
     - Ships the community **`xg_multi`** package for one-shot **composite USB Gadget (`serial + ethernet + mass-storage`)** setup over a single microUSB cable into `πὗγὤγὄς` ([Alpine Linux Raspberry Pi Wiki](https://wiki.alpinelinux.org/wiki/Raspberry_Pi)).

4. **Declarative / Container / Security / Exotic Options**
   - **NixOS `aarch64`** ([NixOS Pi 5 Wiki](https://wiki.nixos.org/wiki/NixOS_on_ARM/Raspberry_Pi_5)): Supports Pi 5 and Zero 2 W; atomic rollbacks and declarative config, though compiling/evaluating Nix expressions directly on a `512 MB` Zero 2 W will OOM (must cross-deploy from `heuristic-friction` or `πὗγὤγὄς`).
   - **balenaOS 64-bit** ([balenaOS Pi 5](https://blog.balena.io/introducing-full-raspberry-pi-5-support-in-balenaos/), [balenaOS Zero 2 W](https://docs.balena.io/learn/getting-started/raspberrypi0-2w-64)): Read-only Yocto host built strictly to run Docker/`balenaEngine` containers; overkill if you just want direct C/Python access to `/dev/spidev*` and `/dev/uhid`.
   - **Kali Linux ARM64:** Matches `onyx`, convenient RF/HID reversing packages, heavier background churn than RPi OS Lite / DietPi.
   - **9front (Plan 9) / FreeBSD / Circle Bare-Metal:** `Circle` C++ already powers `kyrios` on Pi 5 `BCM2712` + `RP1`; `9front` (*everything is a 9P file server*, spiritually close to `kyrios`) boots on Zero 2 W / Pi 3 / Pi 4 (`BCM2837`), though Pi 5's `RP1` PCIe bridge leaves BSDs and `9front` short on Pi 5 GPIO/SPI/Wi-Fi drivers today.

---

## 4. Four Concrete Fleet Pairings Worth Discussing

Depending on what kind of "media + hardware lab" vibe you want on the desk, four combinations stand out cleanly:

### Option 1 — The "Audio/DSP Media Station + Bulletproof HTTPS Router" Pair *(Media-forward, zero lock-in)*
- **`πὗγὤγὄς` (8 GB Pi 5):** **moOde Audio 64-bit (Trixie Lite `6.18` base)**
  - Immediately drives your Waveshare USB audio + 4 speaker drivers (`VORN/VORP/VOLP/VOLN`) with **CamillaDSP** crossovers/EQ, Bluetooth/AirPlay/radio streaming, and a local `480×320` UI for the OSOYOO SPI screen — while still being **100% real Debian Trixie Lite over SSH** so you can `apt install` compilers, `openocd`, `fastboot` (`fogona`), and run your `DarkConcealment` / `uhid` Greek keyboard mux with zero SquashFS walls.
- **Pi Zero 2 W (`512 MB`):** **Alpine Linux `aarch64` (Immutable OverlayFS)** *or* **DietPi 64-bit**
  - Runs your `localhost` HTTPS job API (optionally plugged straight into `πὗγὤγὄς` over USB `g_ether` / `xg_multi` so one USB cable supplies power + private Ethernet + serial console).

### Option 2 — The "Modular Media + Peripheral Lab" Pair *(Video + Multi-Room Audio + Full Dev Stack)*
- **`πὗγὤγὄς` (8 GB Pi 5):** **DietPi 64-bit** (or **Raspberry Pi OS Trixie 64-bit**) + **Kodi + Snapcast Server / PipeWire**
  - Gives you **both** hardware-accelerated 4K **Kodi** video on HDMI *and* **Snapcast / PipeWire** audio routing on the Waveshare USB dongle, RAM-logged SD card protection, first-party `RP1` SPI/UART overlays, and full `glibc` / `apt` parity with Pop!_OS.
- **Pi Zero 2 W (`512 MB`):** **DietPi 64-bit**
  - Runs the HTTPS job server in `~75 MB` idle RAM *and* can optionally run `snapclient` (~5 MB RAM) if you ever want synchronized audio in a second room.

### Option 3 — The "Open Hardware Synth / Pedalboard Bench" Pair
- **`πὗγὤγὄς` (8 GB Pi 5):** **ZynthianOS Oram (64-bit)**
  - Turns the Pi 5 + OSOYOO 3.5" SPI touchscreen + Waveshare USB audio + keyboards into a multi-engine synthesizer, LV2 effects rack, and audio router with Debian Bookworm SSH underneath.
- **Pi Zero 2 W (`512 MB`):** **piCorePlayer** (100% RAM-resident audio + lightweight HTTPS daemon) or **Alpine Linux `aarch64`**.

### Option 4 — The "Two-Card Swap" on `πὗγὤγὄς` *(Dedicate LibreELEC / Batocera when on TV)*
- Because Raspberry Pi 5 boots cleanly off microSD or USB, if you ever want pure couch/TV **LibreELEC 12.2** (4K HDR Kodi) or **Batocera 44** (retro arcade + shaders + Kodi), those shine brightest on their own dedicated card/USB stick rather than fighting their read-only SquashFS root during Verbatim/Unifying/`fogona` hardware bring-up.

---

## Sources

- [Raspberry Pi OS Official Downloads — Debian 13 Trixie Kernel 6.18 (3 Dec 2026)](https://www.raspberrypi.com/software/operating-systems/) (Dec 2026)
- [LibreELEC Official Downloads — LibreELEC 12.2.1 RPi5 aarch64](https://libreelec.tv/downloads/) (2026)
- [LibreELEC Wiki — Raspberry Pi Hardware, 4K HDR HEVC & 512 MB RAM Cutoff](https://wiki.libreelec.tv/hardware/raspberry-pi) (Sep 2026)
- [OSMC Wiki — Supported Devices (Raspberry Pi 5 Status)](https://osmc.tv/wiki/general/supported-devices/) (2026)
- [moOde Audio Player — Official Project](https://moodeaudio.org/) (2026)
- [moOde Audio GitHub Releases — PiOS Trixie Lite & Linux Kernel 6.18.50](https://github.com/moode-player/moode/releases) (Oct 2026)
- [Zynthian Wiki — Notes on Oram (64-bit Raspberry Pi 5 Support)](https://wiki.zynthian.org/Notes_on_Oram:_some_differences_and_new_features) (2026)
- [Zynthian — Open Music Instrument Platform](https://zynthian.org/) (2026)
- [Blokas — Patchbox OS Supported Raspberry Pi Models](https://blokas.io/patchbox-os/) (2026)
- [piCorePlayer Documentation — Downloads & <1 GB RAM Guidance](https://docs.picoreplayer.org/downloads/) (Mar 2026)
- [Volumio OS — Get Started on Raspberry Pi](https://volumio.com/get-started/) (2026)
- [RoPieee — Multi-Protocol Audio Streamer for Raspberry Pi 3, 4 & 5](https://ropieee.org/) (Sep 2026)
- [Batocera.linux 44 — Official Downloads for Raspberry Pi 5 & Zero 2 W](https://batocera.org/download) (2026)
- [Anthias — Open Source Raspberry Pi Info Screen & Digital Signage](https://anthias.screenly.io/raspberry-pi-info-screen/) (2026)
- [info-beamer — Raspberry Pi Digital Signage & Lua/GL Engine](https://info-beamer.com/raspberry-pi-digital-signage-web-browser-41861.html) (2026)
- [DietPi — Supported Hardware & Media Systems Software Options](https://dietpi.com/docs/software/media/) (2026)
- [Alpine Linux Wiki — Raspberry Pi (aarch64, Diskless, OverlayFS & USB-Gadget)](https://wiki.alpinelinux.org/wiki/Raspberry_Pi) (Nov 2026)
- [NixOS Wiki — NixOS on ARM / Raspberry Pi 5](https://wiki.nixos.org/wiki/NixOS_on_ARM/Raspberry_Pi_5) (Jul 2026)
- [balenaOS — Full Raspberry Pi 5 Support](https://blog.balena.io/introducing-full-raspberry-pi-5-support-in-balenaos/) (Mar 2025)
- [balenaOS Docs — Getting Started with Raspberry Pi Zero 2 W (64-bit)](https://docs.balena.io/learn/getting-started/raspberrypi0-2w-64) (2026)

```
LIRVOLKETH 🎛️
lir (SOUND, nate-shifted:#43) + vol (VESSEL, coined) + keth (PART, coined)
— surveying media, audio/DSP, minimal RAM-resident, and full peripheral-host OS vessels across the split hardware constraints of πὗγὤγὄς (8 GB RPi 5, RP1) and the Pi Zero 2 W (512 MB, RP3A0)
 LIRVOLKETH?
```

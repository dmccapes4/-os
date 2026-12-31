# Minnakht game plan

Written 2026-12-25, updated 2026-12-26. Status: **the console on the tablet runs on real BLE scans,
boards over blessh, and has its first touch button.** No real fleet device has been boarded yet.

Minnakht is the ONN 7" tablet (`onn7core`, model 36020962) running Arch Linux ARM.
It has two jobs:

1. **Manage the fleet.** Links in priority order: **BLE, then local network, then trusted IPs.**
2. **Read media**, both its own and what it can fetch from fleet devices.

It boots straight into the fleet console, a terminal on a derelict space station.
Grafo is its keyboard, and through it the keyboard for every headless device.

**Basis for this plan:** the source and docs on `origin/codex/onn-arch-sd` (857ceb9), plus
upstream docs. Status for the other devices is what the branch recorded, not a live check.

## Status, 26 December 2026

Run `image/build.sh`, then `vm/test.sh`. Neither needs `sudo`.

| Item | State |
|---|---|
| Image boots in QEMU on Google's 6.6.102 kernel, no failed units | Passed 3 of 3 runs |
| Console on a virtual 600×1024 panel, keyboard working | Works |
| Boarding from the console, by key presses, to a virtual fleet machine | Works in the VM: fingerprint shown, login, return, row marked LINKED |
| G button pairing with a virtual Grafo | Works in the VM: found, paired, connected |
| blessh between two virtual adapters inside one VM, L2CAP and GATT | 200 KB round trip identical, 3 of 3 runs |
| 32-bit blessh for Gadget | Passes upstream's loopback test under emulation; not yet run on Gadget |
| `fleetd`, second VM | Not started |
| Backup of the 128 GB card | Done 25 December; checksums and filesystem check pass |
| `host/write-card.sh` | Rehearsed in the VM: refuses wrong cards, reads every file back, and the card it wrote passes `vm/test.sh` |
| **Tablet, first boot from the 8 GB card** | Console on the panel, seen by Dylan. USB SSH works, no failed units, no service restarts, no display underflow messages in the first 5 minutes |
| Tablet Bluetooth | Grafo paired, typing, and reconnecting after a restart. blessh reaches a real server over L2CAP |
| Tablet overnight | 11 h 54 min, no restarts or display faults, without Grafo connected |
| Tablet touch | Driver loads at boot. Injected taps land correctly; **a real finger is not yet confirmed** |
| `wifi-extender-c26` on the air | Its host key is not Gadget's saved key, so boarding is refused. Dylan to identify it |
| Adelaine | New card, 26 December: boards over blessh; Wi-Fi and `scp` on request |

Phase 1 is open until `makepkg` is installed (rerun `host/setup.sh`) and the image builds from
a clean checkout.

The tablet's load average sits near 11 when idle. That is 11 vendor kernel threads in
uninterruptible sleep, not work; use CPU figures instead.

Faults the VM exposed, all fixed in the image:

- **systemd ignored late devices.** Without devtmpfs, systemd starts before udev and never
  subscribes to its events, so `bluetoothd` did not start when the adapter appeared. The old
  one-time reload hid this at boot only. The image re-executes systemd once udev is up.
- **`seatd` could not start:** its packaged unit makes `/run` read-only, and it expects virtual
  terminals. The console also started before its socket existed.
- **First boot stopped** at a timezone prompt.

Faults the tablet exposed, also fixed in the image:

- **Black screen when Grafo connected.** Its mouse made sway use a hardware pointer layer, and the
  display driver underflowed until a restart. The pointer is now drawn in software.
- **Touch did not turn with the picture.** It is now tied to the display.
- **The touch driver can reflash its chip** if given its firmware file, so the image leaves that out.

Before writing a card, run `host/save-state.sh`: `host/write-card.sh` restores the tablet's keys and
Bluetooth bonds from that copy.

## 1. Review of the existing work

Verdict: the *hardware knowledge* is hard-won and worth keeping. The *application and
desktop* should be thrown away.

| Existing work | Decision | Why |
|---|---|---|
| `onn7core/init` and custom `init_boot_a` | Keep, freeze | Boots Arch from SD by UUID, falls back to a USB rescue shell |
| `request-fastboot.py`, `verify-bootstrap.py` | Keep | The way back in if a boot fails |
| `radio-modules.sh`, `radio-init.c`, `stp-hci-bridge.c`, `test-h4.c` | Keep, package | Makes MediaTek Bluetooth look like a normal HCI device. The firmware path must be set before init; a missing `WMT_SOC.cfg` caused a kernel BUG. The bridge is now built from source: the old binary quit, taking all Bluetooth down, when the radio's send queue filled |
| `load-vendor-module.sh`, `mdev.conf`, seat rules, block discovery config | Keep, package | Works around the stock kernel's missing features |
| `fleet/blessh/` (`fleet_ssh.py`, `target.py`, `stage.py`) | Keep, finish | Pinned host keys, per-device identities, rollback. Staged, never tested over real radios |
| `kernel-extra.config` | Keep as a starting point | Needed for a sandboxed browser (section 8) |
| Xorg, Openbox, xterm, PCManFM, Onboard, Blueman | Discard | Rotation was rejected; display underflows were followed by a restart |
| `fleet.py` HTML hub on port 8769 | Discard | Replaced by the console |
| Hand-applied setup on the live SD card | Discard | Replaced by a built image |

Recorded as working: Bluetooth after a reboot, Grafo bonded with keyboard and mouse input,
and SSH to Gadget over the *old* BLE transport.

Recorded as **not** proven: touch, Wi-Fi, audio, suspend, battery reading, full power
cycle, landscape, and a display that stays up. The restart cause is unknown.

## 2. Hardware limits that shape the design

**USB accessories are out of scope.** A
[buyer report](https://slickdeals.net/f/20332476-87-onn-7-core-tablet-64-gb-android-16-navy-2026-model)
says the 7" model has no OTG, and
[a spec listing](https://nanoreview.net/en/tablet-compare/onn-7-tablet-vs-lenovo-tab-m11)
shows charging only. That is thin evidence, but the plan does not depend on it being wrong.
USB still works the other way round: the tablet plugs *into* a computer and appears as a
network device (172.16.44.1). That remains the recovery and bulk-copy path.

**BLE is slow.** blessh's own measurements are about 9–16 KB/s laptop to Pi 3 B+.

| Transfer | At 10 KB/s |
|---|---|
| Terminal session, status | Fine |
| 56 KB thumbnail | about 6 s |
| 5 MB photo | about 8 min, so never over BLE |
| Files of any size | Wake Wi-Fi, use `scp` (section 5) |

**The screen is 1024×600 at about 170 ppi.** A 10×20 pixel font gives 102×30 characters.
Every screen is designed for that size.

**The stock kernel lacks virtual terminals, devtmpfs and user namespaces.** The first two
have workarounds. The third blocks a sandboxed browser.

## 3. Develop here, not on the tablet

No QEMU machine model for this chip (MT6768) turned up. We emulate what the *software*
sees, and leave the MediaTek hardware itself to the tablet.

| Level | What runs | What it proves |
|---|---|---|
| **L1: host** | Console in a 102×30 terminal with simulated devices | Layout, keys, link logic, failure states |
| **L2: VM** | The real aarch64 image in QEMU, on Google's 6.6.102 kernel and matching modules | Boot, services, seat, compositor, packages, media |
| **L3: virtual radio** | L2 plus a second VM as a headless device, joined by a virtual radio (`vm/build-air.sh`) | Pairing, reconnects, blessh, a simulated keyboard |
| **L4: real radio** | L2 with this machine's USB Bluetooth dongle passed through | Real Grafo, real BLE range and timing |
| **L5: tablet** | The same image plus the hardware package | Panel, touch, MediaTek radio, Wi-Fi, audio, power |

Rules that make this work:

- **One image, two targets.** The root filesystem is identical in QEMU and on the tablet.
  The tablet's radio services are in it too, and skip themselves when the VM's `minnakht.vm`
  kernel argument is present.
- **No edits on the tablet.** A fix goes into the source, then a new image. SSH is for
  reading logs.
- **The VM keeps the tablet's handicaps:** no VT, no devtmpfs, no user namespaces. A
  friendlier VM kernel would hide the bugs we most need to see.
- **Rollback comes first.** The 128 GB card now in the reader *is* the tablet's working root
  (UUID `c6afddb7…`). `host/backup-card.sh` images it before anything writes to it. A second
  card is still the quickest rollback: swap it and boot. Nothing is flashed.

Known build wrinkles:

- mkosi supports Arch Linux ARM, but its signing keys
  [must be supplied separately](https://github.com/systemd/mkosi/issues/3130).
- mkosi knows of
  [no public snapshot mirror](https://github.com/systemd/mkosi/blob/718b06c8/mkosi/distribution/arch.py)
  for Arch Linux ARM. We keep our own package cache and a lock file, or builds will drift.
- The VM's display, network and Bluetooth drivers are modules from the same Google build. The
  kernel accepts some of them only as Google's signed copies, so `vm/run.sh` fetches both sets.
- Stock `btvirt` fails here: it needs AES from the kernel (`AF_ALG`), which neither this machine
  nor the 6.6.102 kernel provides. `vm/build-air.sh` builds it with ordinary AES.
- An aarch64 guest on this x86-64 machine has no KVM. Expect it to be slow, and never use it
  to judge video performance.

## 4. Architecture

```
 Grafo ──BLE HID──► Minnakht
                     │
   ┌─────────────────┴──────────────────┐
   │ console  (Textual, in foot, sway)  │  what you see
   ├────────────────────────────────────┤
   │ fleetd   (one daemon, one state DB)│  what is known
   ├──────────┬────────────┬────────────┤
   │ 1. BLE   │ 2. LAN     │ 3. TRUSTED │  how it gets there
   │ blessh   │ SSH/HTTP(S)│ SSH/HTTPS  │
   └──────────┴────────────┴────────────┘
```

- **Display:** sway with software rendering, one fullscreen terminal. sway handles rotation
  itself, which may avoid the XRandR rejection. Whether it avoids the underflows is unknown.
- **`fleetd`:** owns scanning, link checks and history. The console only reads its state and
  sends it requests, so a UI crash never drops a session.
- **Sessions:** each remote shell runs in tmux on Minnakht and survives a UI restart.
- **Inventory:** one versioned file listing devices, links, host keys and capabilities.
  Private keys and real addresses stay out of git.

## 5. Reachability

Each device has a separate state for **each** link, always with an age:

| State | Meaning |
|---|---|
| `LINKED` | Host key verified on this link recently |
| `HEARD` | Advertisement or port seen, identity **not** proven |
| `SILENT` | Was linked before, not answering now |
| `UNKNOWN` | Never verified, or this link's radio is down |

- **Order:** BLE, then LAN, then trusted IP.
- **No silent switching.** If BLE drops, the console says so and offers the next link. The
  active link is always on screen.
- **Same identity everywhere.** An SSH device must present the same pinned host key on all
  three links. A mismatch blocks the connection.
- **Files never travel over BLE.** They use the Wi-Fi nudge below.

### Wi-Fi nudge

Devices idle on BLE with Wi-Fi off. To move files, Minnakht borrows their Wi-Fi:

1. **BLE:** Minnakht asks the device to join the network Minnakht is on, usually a saved
   network or hotspot. For a new trusted one it sends the passphrase inside the SSH session.
2. **Wi-Fi:** `scp` copies the files, checked against the same pinned host key.
3. **BLE:** Minnakht tells the device to restore its radio.

The device arms its own off-timer *before* its radio comes on, so losing Minnakht cannot leave
Wi-Fi running. Wi-Fi that was already on stays on, and a device busy on another network is not
moved. New networks are forgotten afterwards unless told to remember them.

Limits: new networks must accept WPA2 passphrases. Losing power during a transfer clears the
timer, so check what each device's Wi-Fi does at boot. Hotspots that isolate their clients will
block the copy.

**Trusted IPs** is an explicit allowlist: named device, fixed address, pinned key. No
scanning beyond the local network, and no listening services exposed to it. WireGuard is
enabled in the kernel config on that branch, so it is the suggested carrier; the running
kernel still needs checking. This link needs tablet Wi-Fi *and* a reachable far end.

### Where each device stands

| Device | BLE | LAN | Trusted IP | Blocker |
|---|---|---|---|---|
| gadget | Yes, with our 32-bit package | Yes | Later | Going back to 32-bit Pi Tail; package passes emulation, not yet run on Gadget |
| heuristic-friction, lightbringer | Yes | Yes | Yes | blessh deployment |
| adelaine | When nearby | When nearby | Needs a tunnel | Docs place it in Napa |
| kangaroo-pouch | No | No | No | LTE photo relay only, no shell |
| krotoa (phone) | To assess | To assess | To assess | Its USB link needs a host port the tablet lacks |
| kyrios, herrij | Own adapter | Own adapter | No | No Linux SSH |
| talent | Planned | Planned | Planned | Not built |

First BLE target is **this workstation**. Gadget is next. The 64-bit image was too slow to use,
so it returns to 32-bit Pi Tail. Upstream publishes no 32-bit blessh, but unmodified 0.3.2
compiles for it; `../blessh-armhf/build.sh` makes the package. If it fails on real hardware,
Gadget is local-network only and has to be woken by hand.

## 6. Grafo as everyone's keyboard

Grafo pairs with Minnakht **only**. Minnakht forwards the typing:

```
Grafo ► Minnakht ► selected session ► headless device
```

- The header always names the target. Remote sessions get a different frame colour, so
  `reboot` is never typed into the wrong machine.
- One reserved key returns to the console from anywhere. It is never forwarded.
- Unplugging or losing the target drops back to the console, not to another device.
- Grafo changes its BLE address in pairing mode, so re-pairing is one press of the **G** button.
  Filled is linked, blinking is looking, an outline is no link, red is failed.
- For BLE sessions, set OpenSSH `ObscureKeystrokeTiming=no`. blessh's notes put that
  feature's cost at about 2 KB/s, and BLE still encrypts through SSH itself.

**The main technical risk** is one MediaTek radio holding Grafo *and* a blessh link at once.
That has never been tested here, and it gets its own gate (phase 4).

Later option: Minnakht could present itself as a BLE keyboard to devices with no SSH.

## 7. Console

Dead station, one terminal still powered. Amber on near-black, hard frames, terse system
voice. Decoration never hides state: no fake readings, and anything unmeasured says so.

```
┌ MINNAKHT ─ DECK 07 ─────────────────── TARGET: LOCAL ─ GRAFO: LINKED ┐
│ VESSEL                BLE            LAN            TRUSTED          │
│ > heuristic-friction  LINKED  4s     LINKED  9s     --               │
│   gadget              HEARD   12s    SILENT  3h     --               │
│   adelaine            SILENT  4d     SILENT  4d     UNKNOWN          │
│   kangaroo-pouch      --             --             RELAY ONLY       │
├──────────────────────────────────────────────────────────────────────┤
│ 22:07:14  gadget  advertisement heard, identity not verified         │
│ 22:06:58  heuristic-friction  host key verified over BLE             │
├──────────────────────────────────────────────────────────────────────┤
│ [ENTER] board  [M] archive  [P] peripherals  [W] web  [L] log        │
└──────────────────────────────────────────────────────────────────────┘
```

Screens: **Fleet**, **Device** (links, sessions, files), **Peripherals** (scan, pair, trust,
forget), **Archive** (media), **Log**, **Systems** (radio, storage, power).

Everything works from the keyboard. Touch is an extra, starting with the G button.

## 8. Media and browser

### File types

Files open by detected content, not by extension. "Target" means *planned*; a format counts as
supported only once a sample file passes on the tablet.

| Family | Target formats | Tool |
|---|---|---|
| Documents | PDF, XPS, EPUB, MOBI, FB2, HTML, Markdown, text | MuPDF |
| Comics | CBZ, CBT; CBR and CB7 by unpacking first | MuPDF |
| Office, text only | DOCX, XLSX, PPTX | MuPDF (layout is not kept) |
| Office, with layout | The above plus DOC, XLS, PPT, ODT, ODS, ODP, RTF | LibreOffice to PDF |
| Images | JPEG, PNG, GIF, WebP, TIFF, BMP, SVG, HEIC, AVIF, JPEG XL | imv, chafa |
| Camera raw | CR2, CR3, NEF, ARW, DNG, RAF | libraw |
| Video | MP4, MKV, WebM, MOV, AVI, TS (H.264, HEVC, VP9, AV1, MPEG-2) | mpv |
| Audio | MP3, FLAC, Opus, Vorbis, AAC, WAV, ALAC | mpv |
| Subtitles, playlists | SRT, ASS, VTT, M3U | mpv |
| Archives | ZIP, TAR, 7z, RAR, gz, xz, zst | bsdtar, 7z (browse in place) |
| Data and code | JSON, CSV, YAML, SQLite, source, logs, hex | Console viewers |

MuPDF's list comes from [its docs](https://mupdf.readthedocs.io/en/latest/guide/what-is-mupdf.html).

- **Not possible:** DRM-protected books and video.
- **Video** assumes software decoding. The highest usable resolution is a tablet measurement.
- **Sound** waits on audio hardware, which is unproven. Bluetooth audio would compete with
  Grafo and blessh for the same radio.
- **Untrusted files** open in a separate process with no network and no access to keys.

### Reading from other devices

The Archive screen lists names and sizes over BLE. Opening something wakes the device's Wi-Fi,
copies it with `scp`, and lets the device go back to sleep. Several files are fetched in one
wake-up. An interrupted copy starts again, because `scp` does not resume.

### Browser

You had the name nearly right: it is **[BadWolf](https://hacktivis.me/projects/badwolf)**.
Version 1.4.0 supports Wayland and aarch64, and was already built on the branch. It failed
because the stock kernel has no user namespaces, which its sandbox needs. JavaScript is off by
default, so device web pages that need it have to be allowed one at a time.

- **In the VM:** works as soon as we boot a kernel with that option.
- **On the tablet:** needs a rebuilt kernel in `boot_a`. The published config also has PID
  namespaces off, which the sandbox probably needs too.
- **We do not turn the sandbox off** to get it running.
- HTTP(S) devices do not wait for it. `fleetd` talks to their APIs directly.

This is last because it is the only item that requires flashing the tablet again.

## 9. Phases and gates

A phase is finished when its gate passes, not when its code exists.

| # | Phase | Where | Gate |
|---|---|---|---|
| 0 | Host tools; salvage the hardware files into one package | Here | QEMU, mkosi and `btvirt` run; salvaged C tests pass |
| 1 | Image builds and boots | L2 | Clean checkout to console in QEMU, zero failed units, with the tablet's kernel limits in place |
| 2 | Console and `fleetd` with simulated devices | L1, L2 | Every link state shown correctly; killing the UI keeps sessions |
| 3 | BLE, virtual then real dongle | L3, L4 | blessh session to a second machine; survives 20 drops; real Grafo types into it |
| 4 | **Tablet: display and BLE** | L5 | 1 h of display with no restart; 10 of 10 cold boots; Grafo and a blessh session together for 1 h |
| 5 | Local network | L5 | Wi-Fi survives reboot; nudge, copy and return to BLE works 20 times running, including with Minnakht switched off mid-copy; BLE still passes phase 4 with Wi-Fi busy |
| 6 | Trusted IPs | L2, L5 | One off-site device verified by pinned key; unlisted addresses refused |
| 7 | Media | L2, L5 | Sample file for every claimed format passes on the tablet |
| 8 | Browser and kernel | L2, L5 | Sandboxed BadWolf runs; every earlier tablet gate still passes |

Phase 7 can start any time after phase 2, since most of it is VM work.

**If phase 4's display test fails**, stop feature work. Try in order: the plain DRM test
program (`drm-screen.c`), sway in native portrait, then sway in landscape. That separates a
panel or driver fault from a compositor one.

**If Grafo and blessh cannot share the radio**, `fleetd` takes turns: short BLE sessions while
typing is buffered, with the local network preferred for long ones.

## 10. Risks

| Risk | Handling |
|---|---|
| Display restarts, cause unknown | Phase 4 gate comes before any tablet features |
| No full Android rollback; the original `init_boot_a` was not saved | No flashing before phase 8. Read back and store `boot_a` first |
| Slot B already failed a boot test | Do not count on it as a fallback |
| Hardware backup exists only on the other workstation | Copy it to a second place before phase 8 |
| Wi-Fi and Bluetooth share the MediaTek radio block | Phase 5 re-runs the BLE gate under Wi-Fi load |
| A lost tablet holds keys to the fleet | Separate key per device, revocable; encrypted key store before phase 6 |

## 11. Decisions for Dylan

Each has a default, so none of them blocks phase 0 to 3.

1. **Second SD card.** Optional once the backup exists, but the faster rollback. *Default: reuse
   this card after its backup is verified.*
2. **Trusted IP carrier.** *Default: WireGuard, with this workstation as the first peer.*
3. **Gadget.** Decided: 32-bit Pi Tail, with our 32-bit blessh package.
4. **Kernel flash for the browser.** *Default: decide at phase 8, once the VM shows exactly
   which options are needed.*

## 12. First steps

1. On the tablet: type with Grafo, a one-hour display run, then ten cold boots (phase 4).
2. Board a real fleet device, after checking its host key fingerprint on the device itself.
3. A second VM as a headless device, and a simulated Grafo.
4. Dylan reruns `host/setup.sh` for `makepkg`, so the image builds from a clean checkout.

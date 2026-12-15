# `gadget/` — RetroFlag GPi Case 2W Koine Greek Handheld (Raspberry Pi Zero 2 W)

Hardware-verified KMS boot configuration, minimal English X11 launcher, and **640×480 Koine Greek Reader** (`SBLGNT` + `5,466`-lemma MorphGNT English lexicon + spoken audio + `3×3` polytonic lattice + `ddgr`/`w3m`) running on **Debian 12 (Raspberry Pi OS Lite arm64)** inside a RetroFlag GPi Case 2W (`512 MB` RAM, 2.4 GHz Wi-Fi).

## Current camera integration — 14 December 2026

Gadget also controls Adelaine and stores its photographs. Read the
[Adelaine connection guide](ADELAINE_CONNECTION_HANDOFF.md) for the current
network ownership, SSH identities, button presets and known viewer limitations.

- Adelaine normally uses Breakdown at `10.0.0.241`; Gadget was last reached at
  `10.0.0.159` as `dylan`.
- Terminal retrieval now copies a JPEG over SSH into `~/adelaine-images/`,
  checks the size/hash, and returns to the terminal. It does not launch a viewer.
- The separate **Adelaine Photos** app uses Tk/X11 and FFmpeg to fit saved images
  to the screen. Its intended monitor/cycle/exit controls are documented, but
  reported exit/gamepad problems have not been requalified as fixed.
- The Adelaine radio window now has device controls on page 2 (Whisplay toggle,
  Grafo reconnect, camera start/stop) and capture intervals on page 3. Default
  capture is one JPEG per second; L/R changes pages. Open it with
  `make -s -C /scripts adelaine_radio`.
- Lighttpd on Adelaine is disabled. Local control uses SSH and falls back to
  BLE when Adelaine is offline.
- Krotoa's [on-demand relay](../krotoa/PHOTO_REQUESTS.md) temporarily owns a
  hotspot visit. Do not issue competing manual network changes during a visit.
  Further hotspot tests are currently paused.

## Routine development: Git, SSH and installed files

From the workstation, use the private identity corresponding to the public key
authorized on Gadget:

```sh
ssh -i ~/.ssh/id_gadget -o IdentitiesOnly=yes dylan@10.0.0.159
```

On Gadget, the current source checkout is `~/kyrios-os`:

```sh
git -C ~/kyrios-os status --short
git -C ~/kyrios-os remote -v
# When local changes are accounted for and the desired commits are pushed:
git -C ~/kyrios-os pull --ff-only
```

The home directory is not itself a Git repository. An ordinary reboot keeps
files, remotes and settings; it does not boot a fresh disposable OS image.
Git pulls update only the checkout. The launcher still loads installed files
from `/opt/gpi-menu`, `/opt/gpi-pad`, `/opt/gpi-reader` and `/opt/gpi-video`.
Terminal scripts live in `/scripts`; `~/scripts` is its convenience symlink.

For a small edit, update/version its source, copy only that file to its runtime
location and restart that app. Preserve local Makefile bindings and open editor
work. `/scripts` is writable by dylan; `/opt` changes require operator sudo.
No full installer or reboot is needed for every Python/shell edit.

The current Adelaine radio launcher can load `radio_deck.py` from the checkout
for development. That does **not** make every app live-reloading. A running
Python process usually needs to be relaunched to load changed code. The latest
targeted rollout updated `/scripts` and the checkout, but not the root-owned
`/opt/gpi-pad/radio_deck.py`; other launch paths may still use that older copy.

Python dependencies are declared in
[handheld/requirements.txt](handheld/requirements.txt). Off-device work uses an
isolated environment; on-device provisioning prefers Debian packages.
Tkinter, FFmpeg, X11, BlueZ and system input permissions are OS dependencies,
not packages supplied by that requirements file.

`handheld/install-handheld.sh` remains appropriate for a deliberate full
install. `handheld/upgrade-gadget.sh` also runs that installer and uses rsync
with `--delete`; it is not the default edit/debug workflow. Read the
[development guide](handheld/README.md) before choosing a deployment path.

## Hardware photographs (`images/gadget-*.jpg`)

| File | Description |
| --- | --- |
| [`images/gadget-01-koine-reader-john-1.jpg`](images/gadget-01-koine-reader-john-1.jpg) | **Koine Greek Reader (John 1:1–5)** running on the GPi Case 2W 3.0" `640×480` IPS panel in `WORD MODE`, highlighting `«ἦν»` (`Verb · 3rd person · Imperfect · Active · Indicative · Singular`). |
| [`images/gadget-02-english-lexicon-arche.jpg`](images/gadget-02-english-lexicon-arche.jpg) | **English Lexicon, Grammar & Pronunciation Modal** inspecting `ἀρχῇ` (`John 1:2`, `Noun · Dative · Singular · Feminine`, `[arkhĒ]`, Strong's `G746`, smooth breathing + circumflex + iota subscript `KP_2`). |
| [`images/gadget-03-english-app-launcher.jpg`](images/gadget-03-english-app-launcher.jpg) | **English Scroll-Wheel App Launcher** (`10.0.0.159 · RAM 197/416 MB`) listing Koine Greek Reader, Study Feed & Accent Drills, DuckDuckGo Web Search (`ddgr + w3m`), and Sync & System Status. |
| [`images/gadget-04-ddgr-duckduckgo-terminal.jpg`](images/gadget-04-ddgr-duckduckgo-terminal.jpg) | **DuckDuckGo Terminal Search (`ddgr -n 4` + `w3m`)** in borderless `640×480` X11 `xterm` with `evdev` → `uinput` gamepad mapping. |
| [`images/gadget-05-system-status-https-sync.jpg`](images/gadget-05-system-status-https-sync.jpg) | **System Status & HTTPS Sync** screen showing `Hostname: gadget`, `Wi-Fi IPv4: 10.0.0.159`, `RAM 196/416 MB`, `GPIO 26/27` safe shutdown, and `GPIO 18/19` PWM stereo audio. |

![GPi Case 2W — Koine Greek Reader (John 1)](images/gadget-01-koine-reader-john-1.jpg)

![GPi Case 2W — English Lexicon & Grammar Modal (ἀρχῇ)](images/gadget-02-english-lexicon-arche.jpg)

![GPi Case 2W — English App Launcher](images/gadget-03-english-app-launcher.jpg)

![GPi Case 2W — DuckDuckGo Terminal Search (ddgr + w3m)](images/gadget-04-ddgr-duckduckgo-terminal.jpg)

![GPi Case 2W — System Status & HTTPS Sync](images/gadget-05-system-status-https-sync.jpg)

---

## Direct `640×480` UI captures (`images/ui-*.png`)

| File | Description |
| --- | --- |
| [`images/ui-01-english-app-launcher.png`](images/ui-01-english-app-launcher.png) | English Scroll-Wheel App Launcher (`640×480`, **1. Koine Greek Reader** selected). |
| [`images/ui-02-koine-reader-john-1-logos.png`](images/ui-02-koine-reader-john-1-logos.png) | Koine Greek Reader on John 1:1 with `λόγος` highlighted and live English gloss/parse in the footer. |
| [`images/ui-03-english-lexicon-grammar-logos.png`](images/ui-03-english-lexicon-grammar-logos.png) | English Lexicon, Grammar & Pronunciation card for `λόγος` (`λόγος, ου, ὁ`, Strong's `G3056`, Danker/BDAG & Dodson entries). |
| [`images/ui-04-study-feed-accent-drills.png`](images/ui-04-study-feed-accent-drills.png) | Study Feed & Ottentos `KP_*` accent/breathing drill cards (`φῶς`, `ζωή`, `ἀρχή`, `λόγος`, `KP_2`, `KP_4`, `KP_6`, `KP_8`). |
| [`images/ui-05-polytonic-3x3-lattice-search.png`](images/ui-05-polytonic-3x3-lattice-search.png) | `3×3` Breath × Cadence polytonic composition lattice (`ἥ` selected) with live search across `5,466` Greek NT lemmas. |
| [`images/ui-06-sblgnt-chapter-selector.png`](images/ui-06-sblgnt-chapter-selector.png) | SBLGNT chapter selector (`John 1–4`, `1 John 1–5`, `Matthew 4–7`, `Mark 1`). |
| [`images/ui-07-ddgr-dpad-keyboard-popup.png`](images/ui-07-ddgr-dpad-keyboard-popup.png) | Floating `624×294` D-Pad QWERTY Keyboard Popup over `ddgr` (`Select` summons, `Flag` enters query & drops). |
| [`images/ui-08-ddgr-retro-thumbwheel-popup.png`](images/ui-08-ddgr-retro-thumbwheel-popup.png) | RetroFlag contrast-wheel-inspired Dual-Drum Text Wheel (`CHAR WHEEL` + `WORD / !BANG / RECENT HISTORY DRUM`). |

![UI — Koine Greek Reader (John 1)](images/ui-02-koine-reader-john-1-logos.png)

![UI — English Lexicon & Grammar (λόγος)](images/ui-03-english-lexicon-grammar-logos.png)

![UI — Study Feed & Accent Drills](images/ui-04-study-feed-accent-drills.png)

![UI — 3x3 Breath x Cadence Lattice & Search](images/ui-05-polytonic-3x3-lattice-search.png)

---

## Directory layout

```text
boot/
  gpicase2w-config.txt        Complete KMS /boot/firmware/config.txt (640x480 19.2 MHz DPI, PWM audio, GPIO 26/27 shutdown)
images/
  gadget-01-koine-reader-john-1.jpg      Hardware photo: Koine Greek Reader on John 1:1–5
  gadget-02-english-lexicon-arche.jpg    Hardware photo: English Lexicon & Grammar card (ἀρχῇ)
  gadget-03-english-app-launcher.jpg     Hardware photo: English Scroll-Wheel App Launcher
  gadget-04-ddgr-duckduckgo-terminal.jpg Hardware photo: DuckDuckGo terminal search (ddgr + w3m)
  gadget-05-system-status-https-sync.jpg Hardware photo: System Status & HTTPS Sync screen
  ui-01-english-app-launcher.png         Native 640x480 capture: English App Launcher
  ui-02-koine-reader-john-1-logos.png    Native 640x480 capture: Koine Reader on John 1:1 (λόγος)
  ui-03-english-lexicon-grammar-logos.png Native 640x480 capture: English Lexicon & Grammar modal
  ui-04-study-feed-accent-drills.png     Native 640x480 capture: Study Feed & KP_* accent drills
  ui-05-polytonic-3x3-lattice-search.png Native 640x480 capture: 3x3 Breath x Cadence Lattice & search
  ui-06-sblgnt-chapter-selector.png      Native 640x480 capture: SBLGNT passage picker
  ui-07-ddgr-dpad-keyboard-popup.png     Native 624x294 capture: ddgr D-Pad QWERTY Keyboard Popup
  ui-08-ddgr-retro-thumbwheel-popup.png  Native 624x294 capture: ddgr Retro Thumbwheel & History Drum
on-device/
  install-gpi-lite.sh         Installs base audio/sync packages and gpi-sync.timer on the booted Pi
  safe-shutdown-gpi2w.py      Optional userspace fallback if kernel gpio-shutdown is not enabled
  wifi-fix-on-pi.sh           Diagnostic & NetworkManager reload helper for 2.4 GHz Wi-Fi on the Pi
handheld/
  install-handheld.sh         Configures en_US.UTF-8 X11 auto-boot on tty1, Openbox, /opt/gpi-menu, /opt/gpi-reader, /opt/gpi-pad, /scripts
  build_seed_bundle.py        Compiles SBLGNT chapters + 5,466-lemma MorphGNT English lexicon into seed_data/
  menu/
    launcher.py               640x480 English Scroll-Wheel App Launcher (Select: Terminal, Start: Reboot, RetroFlag: Raw Stats)
    wifi_nm.py                NetworkManager multi-profile Wi-Fi priority manager (Twinkle -> iPhone -> Krotoa) & D-Pad keyboard
    system_ops.py             BlueZ BLE/Bluetooth pairing, Mobile Networking (hotspot/USB/BT PAN), and raw hardware telemetry
    apps/*.json               Extensible launcher plugin manifests (1. Koine, 2. Study, 3. ddgr, 4. Video, 5. System)
  video/
    main.py                   640x480 Handheld Video App (gadget.dylanmccapes.systems/video stream, YouTube search & offline MP4s)
  reader/
    main.py                   640x480 Gamepad-first Koine Greek Reader, English Lexicon/Grammar Modal, Study Feed & 3x3 Lattice
    morphology.py             Plain-English MorphGNT parse decoder, Koine pronunciation cues & diacritic guide
    lattice.py                3x3 Breath x Cadence + KP_2 Iota Subscript composition engine (ottentos rules/*.jsonl)
    sync_client.py            SQLite + JSON offline store (/var/lib/gpi-reader/) & optional HTTPS bundle sync
    audio.py                  Cached ElevenLabs audio playback + offline espeak-ng (-v grc / -v el) fallback
  pad/
    ddgr_session.sh           Borderless 640x480 English xterm running BROWSER="w3m -o confirm_qq=false" ddgr -n 4
    terminal_session.sh       Borderless 640x480 green-on-black xterm login shell launched by Select on the App Launcher
    osk_popup.py              624x294 floating D-Pad Keyboard & Retro Thumbwheel popup
    gpi_video.py              CLI & client library for gadget.dylanmccapes.systems/video + mpv gamepad IPC controller
    script_makefile.py        Discovers /scripts (+x), syncs /scripts/Makefile, and manages [A,B,X,Y,R,L] -> Make targets
    script_deck.py            624x294 floating RetroFlag Script Deck overlay for binding [A,B,X,Y,R,L] to /scripts targets
    xterm_gamepad.py          evdev -> uinput ASCII emitter, ddgr/w3m controller, and Terminal /scripts/Makefile dispatcher
  scripts/
    Makefile                  Default /scripts/Makefile binding B -> hello_gadget (make -s -C /scripts btn-B)
    hello_gadget.sh           Starter executable script bound to B in Terminal mode
  tests/
    test_lattice.py           Unit tests for NFC polytonic Greek composition & phonotactic constraints
    test_gpi_video.py         Unit + HTTP server tests for gadget.dylanmccapes.systems/video client, search & offline store
    test_osk_popup.py         Unit tests for D-Pad keyboard, Retro Thumbwheel drums, and query history
    test_script_makefile.py   Unit + GNU Make execution tests for /scripts/Makefile and Script Deck bindings
    test_sync_and_morph.py    Unit tests for English morphology decoder, diacritic notes & SQLite store
    test_system_ops.py        Unit tests for BlueZ BLE device parsing and vcgencmd throttle bitmask decoding
    test_wifi_nm.py           Unit tests for NetworkManager boot-priority ordering, nmcli argv safety & Wi-Fi keyboard
video_service/
  server.py                   gadget.dylanmccapes.systems/video YouTube -> 640x480 H.264/AAC MP4 service
  gadget-video.service        User systemd unit (127.0.0.1:8778, 4 GiB LRU cache)
  nginx-gadget.conf           Cloudflare Origin TLS nginx vhost for gadget.dylanmccapes.systems
  deploy.sh                   Installs nginx vhost and reloads nginx
sync.env.example              Template for /etc/gpi-reader/sync.env (bundle URL + target directory)
cache/                        Gitignored local OS image cache (*.img.xz)
```

## Full provisioning workflow

This section is for a fresh or deliberately reprovisioned installation. Use
the targeted Git/SSH workflow above for routine changes. Historical screenshots
document the named UI versions and do not establish that newer features work.

1. **Flash standard Raspberry Pi OS Lite (arm64)** using **Raspberry Pi Imager**, configuring hostname (`gadget`), SSH, user credentials, and 2.4 GHz Wi-Fi directly in Imager's OS customization settings.
2. **Apply `/boot/firmware/config.txt` over SSH** (or on the boot partition) and reboot:
   - Replace `/boot/firmware/config.txt` with [`boot/gpicase2w-config.txt`](boot/gpicase2w-config.txt).
   - Keeps `dtoverlay=vc4-kms-v3d,nohdmi` enabled, drives the GPi Case 2W panel at `19.2 MHz` (`rgb666-padhi`), leaves all ~416 MiB Linux RAM intact, routes stereo PWM audio to `GPIO 18/19`, and enables kernel safe shutdown on `GPIO 26` + `GPIO 27`.
3. **Build the offline Koine Greek seed bundle (on host) and deploy over SSH:**
   ```sh
   ./.venv/bin/python gadget/handheld/build_seed_bundle.py
   scp -r gadget/on-device gadget/handheld gadget/sync.env.example dylan@gadget.local:~/gpi/
   scp ottentos/editor/rules/*.jsonl dylan@gadget.local:~/gpi/handheld/rules/
   ssh dylan@gadget.local 'sudo bash ~/gpi/on-device/install-gpi-lite.sh && sudo bash ~/gpi/handheld/install-handheld.sh dylan'
   ```

## GPi Case 2W hardware and original app controls

These mappings describe the original launcher/reader and hardware checks.
App-specific mappings differ: current Adelaine Terminal presets come from
`/scripts/Makefile`, and its Photos app has separate, incompletely qualified
controls. Do not infer a viewer fix from a passing hardware button check.

- **D-Pad (Hat mode):** `AXIS 6` (`Hat0X`), `AXIS 7` (`Hat0Y`) — Navigate words/letters, scroll modals, or move across the 3×3 Lattice.
- **Face buttons (`045e:028e` Xbox `xpad` on `/dev/input/event1` / `js0`):**
  - `A` (`evdev 305` / `BTN 1`, East): Confirm / Launch / Open English Lexicon & Grammar card
  - `B` (`evdev 304` / `BTN 0`, South): Back / Dismiss modal (in Terminal: executes `make -s -C /scripts btn-B`, default `hello_gadget.sh`)
  - `X` (`evdev 307` / `BTN 2`, North): Toggle `PICK WORDS` phrase mode / Unbind in Script Deck
  - `Y` (`evdev 308` / `BTN 3`, West): Toggle `WORD` ↔ `CHAR` cursor mode / Run immediately in Script Deck
- **Shoulders & system:**
  - `L` / `R` (`evdev 310/311` / `BTN 4/5`): Page scroll / Previous or Next chapter / Bindable in Terminal via `/scripts/Makefile`
  - `Select` (`evdev 314` / `BTN 6`): Launcher opens full-screen Terminal; Terminal sends `Ctrl+C`; Koine Reader opens Quick Menu
  - `Start` (`evdev 315` / `BTN 7`): Launcher opens Reboot confirmation; Terminal sends `Enter`; Koine Reader speaks highlighted Greek
  - `RetroFlag` (`evdev 316` / `BTN 8`): Launcher opens Raw System Telemetry Report; Terminal tap opens **RetroFlag Script Deck** (`/scripts/Makefile`), hold (`>= 0.85s`) exits Terminal to Launcher
  - `Star` (bottom-left four-pointed MCU Turbo button): Hold `Star + [A,B,X,Y,R,L]` in Terminal opens the floating On-Screen Keyboard (`Select` inside the Script Deck also opens the keyboard)
- **Side wheels:** Left-edge wheel adjusts LCD backlight brightness; right-edge wheel adjusts speaker/headphone analog volume.
- **Battery-bay micro-USB:** Wired exclusively to the RetroFlag case gamepad MCU, not to the Pi's USB OTG data lines.

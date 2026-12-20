# Krotoa workbench

## Status — 10 December 2026

Prepared and tested on the workstation; **not installed on Krotoa**. The phone
is absent from USB and `172.16.43.1` is unreachable. The last confirmed phone UI
is touch-r11. Do not treat the staged files or these workstation screenshots as
proof of on-device operation.

The home screen has six vertically scrolling cards: ddgr, Peripherals,
KrotoaCam, KrotoaTerminal, Godot Workbench, and Solar System Explorer. Apps
returns to the home screen. Terminal remains an ordinary Bash shell.

## Editable app entry points

Each card invokes `make -C /mk/<app> run`, except the camera, which invokes its
separate capture and upload targets. App directories are `ddgr`, `peripherals`,
`camera`, `terminal`, `godot`, and `solar`. The installer creates missing decks
owned by dylan and preserves existing Makefiles and `/scripts`.

The decks use `.RECIPEPREFIX := >`, allowing recipes to start with `>` when
editing on the phone. Conventional Makefiles still work: the touch Tab key now
sends a literal Tab even with sticky modifiers, and the installer adds
`unset tabstospaces` to dylan's personal nano settings. The actual on-device
`/scripts/Makefile` has not been inspected or changed while disconnected.

Peripherals opens a terminal menu using NetworkManager and bluetoothctl.
There is no replacement network stack or module-loading change here.

## Godot and Solar System Explorer

Godot **4.3 stable, official Linux ARM64** matches the project's declared
version and the installed workstation engine. The downloaded ZIP passed the
publisher's SHA512 check; the extracted ELF is AArch64. This pins compatibility
for the initial installation; it is not a claim that 4.3 is the newest release.

The engine and unimported editable project occupy approximately **702 MiB**.
The workstation import cache is another 213 MiB; phone cache size can differ.
No Android or Linux disk image is created. The phone installer requires 2 GiB
free for transfer, extraction and initial imports, then removes the duplicate
project archive from the phone after successful file installation.

Installed paths:

- Engine: `/opt/godot/4.3-stable/godot`, with `/opt/godot/godot` as its entry point.
- Editable project: `/home/dylan/dev/solar_system_explorer`, owned by dylan.
- Launch/edit: `make -C /mk/godot run`.
- Launch/play: `make -C /mk/solar run`.
- Import log and receipt: `/var/lib/krotoa/godot/`.

Both apps use OpenGL compatibility rendering and X11. The game is capped at
30 fps. The initial editor settings use 70% scale so its minimum width fits
720 pixels, with embedded dialogs; existing personal editor settings are
preserved. Both use the upper 720×844 area with the touch keyboard below.
Copy/Paste use normal editor shortcuts in Godot and terminal shortcuts in
xterm. A larger, adaptive workbench layout remains a future iteration.

The source project is `star_learning/solar_system_explorer/game`. A narrow fix
in `scripts/GalacticView.gd` corrects four type-inference errors that prevented
the existing project from loading in 4.3. Its source, assets and patch are
included in the bundle; `.godot` caches are excluded. The installer performs a
fresh import as dylan before claiming import success. It refuses to overwrite
an existing phone project or engine release.

To validate/stage without touching a phone, from the kyrios-os repository:

```sh
python3 krotoa/tools/prepare_godot_workbench.py
python3 krotoa/tools/install_godot_workbench.py
```

The bundle is `krotoa/artifacts/godot-workbench-4.3/`. Its manifest binds exact
engine and archive hashes. `--refresh-project` intentionally repackages local
source before deployment; an already-deployed bundle is not refreshed.

Once Krotoa is connected, the authorized installation commands are:

```sh
python3 krotoa/tools/install_godot_workbench.py --install
python3 krotoa/tools/install_touch_ui.py touch-20261210-workbench-install --install
```

The UI release name must be unused. Both installers verify Krotoa's serial,
root partition and SSH host key. The UI installer retains its rollback archive
and restarts the UI service. It requires `make` on the phone. No flash or whole
phone reboot is needed.

## KrotoaCam and photo inbox

Take photo saves a JPEG under `~/Pictures/KrotoaCam`; preview appears before a
separate Send action. Opening the app does not capture or send anything.
The client checks V4L2 capture capabilities instead of assuming video codec
nodes are cameras. **The phone camera driver and FFmpeg availability remain
unverified.** A working upload receiver does not establish working camera hardware.

The workstation's enabled user service `krotoa-photos.service` listens only on
`127.0.0.1:8786`. Authenticated uploads are stored durably before local inference.
It uses `llama3.2-vision:latest` through Ollama, constrains title/caption/tags with
a JSON schema, sanitizes filenames, deduplicates by SHA256, and retries inference
when unavailable. Model descriptions remain generated suggestions, not verified
observations. Original image bytes are preserved.

Final images and metadata are in:

- `/home/dylanmccapes/dev/images/krotoa_cam/`
- `/home/dylanmccapes/dev/images/krotoa_cam/krotoa_cam.jsonl`

The JSONL is an event log (`received` then `complete`) keyed by SHA256. A crash
during the final ledger/job update can replay a completion event; consumers
should select the last event per ID. Pending jobs live in hidden directories
under the same root. No test fixture was placed in the production photo inbox.

The upload token lives outside git in `~/.config/krotoa-photos/token`; the UI
installer transfers it through SSH stdin into dylan's private phone config.
It is not part of the UI archive. Uploads require HTTPS and reject redirects.

The public endpoint is **not active yet**. The nginx route is staged, but this
agent process cannot elevate because of the host's no-new-privileges setting.
Run locally:

```sh
sudo bash /home/dylanmccapes/dev/kyrios-os/krotoa/photo_service/deploy-web.sh
```

Cloudflare also needs `krotoa.dylanmccapes.systems` pointing to the same origin
as Gadget with Full (strict) TLS. The hostname did not resolve during this pass.
The script validates nginx and rolls its route back if validation fails.
End-to-end phone-to-public-HTTPS upload remains pending.

## Validation and next device checks

Host checks cover literal Tab and the existing keyboard controls, authenticated
HTTP upload/status, duplicate handling, PNG/JPEG validation, failed-model retry,
the actual Pygame home screen's scrolling and card selection, and a real local
vision-model run against a launcher screenshot in a separate test directory.
Godot's clean import and actual OpenGL game/editor startup were tested using
the workstation engine and a disposable X display. The headless dummy renderer
reported mesh errors; the actual OpenGL run did not report those errors.
This is not ARM64 GPU, audio or thermal qualification.

On reconnection: verify free space and make, inspect the user's Makefile, install,
then test physical Tab/save/make, all six app entries, Godot text input and
Copy/Paste, game touch/audio/rendering, camera capture-node availability, and
explicit preview/send over the published HTTPS endpoint. Preserve the user's
editor state before restarting the UI.

References: [official Godot 4.3 release](https://github.com/godotengine/godot-builds/releases/tag/4.3-stable),
[Godot editor settings](https://docs.godotengine.org/en/4.3/classes/class_editorsettings.html),
[Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs).

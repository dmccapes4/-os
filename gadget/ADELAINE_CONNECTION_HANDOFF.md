# Gadget ↔ Adelaine connection and photo controls

Current guide: 14 December 2026 (Pacific). Adelaine normally boots onto
**Breakdown at `10.0.0.241`**. Earlier handoffs describing it as permanently
offline, automatically preferring Krotoa, or serving `/media` are superseded.

## Ownership and transport

Gadget handles explicit nearby controls over SSH, with BLE as the offline
control fallback. Krotoa can independently request a bounded hotspot visit.
Avoid issuing manual network commands while that visit is active. Keep the
old `krotoa-prefer-hotspot.timer` disabled.

Photos are ordinary numbered JPEG files. FFmpeg captures/decodes them; it is
not a competing file format. **Lighttpd is disabled.** Retrieval saves the file
to disk and does not open a window inside the terminal.

| Connection | Address / credential |
| --- | --- |
| Workstation → Gadget | `dylan@10.0.0.159`, workstation `~/.ssh/id_gadget` |
| Gadget → Adelaine home | `root@10.0.0.241`, Gadget's own `~/.ssh/id_ed25519` |
| Workstation → Adelaine | `root@10.0.0.241`, workstation `~/.ssh/id_adelaine` |
| Adelaine during Krotoa visit | `10.42.0.199/24`, gateway `10.42.0.1` |

The workstation private key is not copied onto Gadget. Public keys authorize
connections; `.pub` files are not SSH private identities. Existing host keys
must remain verified. Gadget's script key can be overridden with `ADELAINE_KEY`;
its preferred host with `ADELAINE_HOST`. Those shell overrides do not change
the Photos application's separately configured constants.

## Terminal controls

These are the supplied Adelaine presets; `/scripts/Makefile` is user-editable
and its current bindings take precedence.

| Button / command | Effect |
| --- | --- |
| A / `setup` | Reach home over SSH or ask BLE to connect; start/check capture |
| B / `retrieve` | Fetch the latest completed JPEG, verify byte count and SHA-256, save locally |
| X / `monitor` | One status check and one retrieval; not a persistent background monitor |
| Y / `recover` | BLE home request, setup, LED off |
| `radio` | Network, device and interval control pages |
| `disconnect` | Drop Adelaine Wi-Fi; subsequent reconnection needs BLE/local access |
| `led` | Toggle camera LED preference |

On Gadget:

```sh
/scripts/adelaine.sh retrieve
# Or the existing Makefile target:
make -s -C /scripts adelaine_retrieve
```

Files are saved under `~/adelaine-images/NUMBER.jpg` (`ADELAINE_IMAGE_DIR` can
override the shell script destination). Local photos remain available when
Adelaine is offline. SSH stdout carries the binary file; no SFTP server is
required on DietPi. A failed checksum does not replace a completed local JPEG.

The `hotspot-test` command is an explicit diagnostic that assumes a manually
running Krotoa AP and pulls an image over BLE. It is not the routine photo
path and should not be run while hotspot testing is paused.

## Whisplay, Grafo and capture controls

Open `make -s -C /scripts adelaine_radio` from the graphical session. L/R
change pages; A/B/X/Y choose the displayed action. The network page is unchanged.

| Page | A | B | X | Y |
| --- | --- | --- | --- | --- |
| 2: devices | Toggle Whisplay | Connect Grafo | Start camera | Stop camera |
| 3: interval | 1 second (1 Hz) | 5 seconds | 10 seconds | 60 seconds |

The new device actions leave the control window open. These are also explicit
terminal commands on Gadget:

```sh
/scripts/adelaine.sh screen toggle    # also on or off
/scripts/adelaine.sh grafo
/scripts/adelaine.sh camera-stop
/scripts/adelaine.sh interval 1      # whole seconds, 1–3600; default 1 Hz
/scripts/adelaine.sh camera-start
/scripts/adelaine.sh device-status
```

Makefile targets are `adelaine_screen`, `adelaine_grafo`,
`adelaine_camera_start`, `adelaine_camera_stop`, and `adelaine_interval`.
The interval target prompts for seconds. The interval script also accepts a
number directly: `/scripts/adelaine_interval.sh 5`.

Controls use the existing SSH path first and BLE when Adelaine cannot be
reached by SSH. They do not turn on Krotoa's hotspot or change Wi-Fi networks.
Grafo reconnect uses its saved trusted bond; wake the keyboard first. It does
not create a new pairing. A failed connection is reported instead of claiming
success. After Grafo was awakened, it advertised a different address. That address
was paired and saved; Adelaine now reports connected and registers its
keyboard/mouse input devices.

Screen-off turns off the backlight, puts the panel controller to sleep and
pauses the local display/shell. It does
not stop capture. Screen-on resumes it; reboot or display restart restores it.
Camera-stop disables automatic camera startup until camera-start (or a full
fleet deployment). Interval changes are saved and restart only an already
running camera. The stream stays open while capturing, even at longer intervals.

Live qualification: SSH controls passed, including screen off/on, stopping
capture, changing the interval while stopped, and a measured 5.025-second
frame gap after restart. Default 1 Hz was restored. Both menu pages rendered.
The BLE fallback currently connects but fails to discover the command
characteristic; it is **not qualified** for these controls. Use home-network
SSH until that service-discovery issue is resolved. No hotspot was started.
See the [test receipt](../fleet/adelaine/evidence/device-controls-20261214.json).

The controls, camera worker and service unit must be deployed together using
`fleet/adelaine/deploy.sh` for a fresh Adelaine installation. Krotoa's separate
on-demand installer is not a replacement for that base camera deployment.

## Monitor connection errors

`make -s -C /scripts adelaine_monitor` performs one status check and downloads
one latest completed image. It does not open a viewer. SSH now allows 15 seconds
for connection setup rather than 3; camera/Bluetooth activity can delay login.
Read-only status/export operations retry once after SSH exit 255 or timeout.
Partial bytes are discarded before a retry and JPEG size/hash validation still
runs. Toggle, pairing and network commands are not automatically replayed.

An error identifies the SSH exit code and saves the last failure at
`~/.local/state/adelaine/last-ssh-error.log` on Gadget. Host-key verification
remains enabled. An authentication or host-key failure still requires fixing
that cause; retrying does not bypass it. The user's earlier 255 was not
reproduced: the original monitor retrieved `1784.jpg` during investigation.
After deployment, the actual Makefile monitor target saved checksum-verified
`1991.jpg` (15,630 bytes), exiting successfully.

## Photos app: separate from retrieval

The launcher entry points to `/opt/gpi-menu/adelaine_photos.py`. The source app
uses Tk/X11 and FFmpeg to fit a stored JPEG to the screen. It does not use
Pygame for this view. It starts with the latest local image, then its own SSH
monitor checks once a minute. It currently has its own home address/key
constants and copies via SSH directly; it does not use the shell helper's
export checksum protocol.

The intended app controls are A/Escape exit, Select monitor toggle,
Left/Right cycle stored images, and Start retrieve. **Exit/gamepad handling
was reported unreliable and has not been requalified.** A successful shell
retrieval is not evidence those controls are fixed. This docs update changes
neither the viewer nor the gamepad layer. Error text should be inspected before
blaming the camera or changing the image format.

## BLE and hotspot behavior

Adelaine advertises the custom control service:

- Service: `a1e10001-ade1-4000-8000-00000000ade1`
- Command characteristic: `a1e10002-ade1-4000-8000-00000000ade1`
- Status characteristic: `a1e10003-ade1-4000-8000-00000000ade1`

Gadget's `adelaine_ble_cmd.py` uses Bleak. Commands include `home`, `hotspot`,
`disconnect`, `status`, `start`, `led-off`, `ble-off`, `screen-toggle`,
`screen-on`, `screen-off`, `grafo-connect`, `camera-start`, `camera-stop`,
`camera-interval SECONDS` and `device-status`. They are explicit
local controls; BLE is not an authenticated internet command API.

The home connection applies DietPi's static address. A hotspot selection
applies the reserved `10.42.0.199/24` directly. Manual selection has no automatic
return deadline. Krotoa's separate `visit TOKEN` / `return TOKEN` protocol
uses a service lease; see [PHOTO_REQUESTS.md](../krotoa/PHOTO_REQUESTS.md).
Do not substitute automatic background scanning for these ownership rules.

## Editing and deployment

The on-device source checkout is `~/kyrios-os`. Git in `~` reports “not a git
repository” because the home directory is not the checkout. A reboot does not
remove a remote or reset files. `git pull --ff-only` updates only committed,
pushed changes in the checkout; it does not install them into `/scripts` or
`/opt`.

Current `/scripts/adelaine.sh` and `adelaine_radio.sh` prefer the checkout's
`gadget/handheld/pad/radio_deck.py` for the radio window when X11 is available.
The root-owned `/opt/gpi-pad/radio_deck.py` was not updated in the latest targeted
rollout. Other launcher paths can still use that installed copy. There is no
general automatic live reload for every app.

Use targeted copies for ordinary changes, preserving `/scripts/Makefile` and
other local edits. The full `install-handheld.sh` and `upgrade-gadget.sh` are
provisioning tools; the latter synchronizes with `--delete` and runs the full
installer. Neither is necessary for every script edit.

## Checks that do not start Krotoa's hotspot

```sh
# On Gadget:
ssh -o BatchMode=yes root@10.0.0.241 /usr/local/sbin/adelaine-net status
ls -lh ~/adelaine-images/

# On Adelaine:
systemctl is-active adelaine-camera.service adelaine-display.service adelaine-ble.service
adelaine-export info
```

The latest targeted script test retrieved `775.jpg` over SSH after lighttpd was
disabled. For capture/display details use [Adelaine's README](../fleet/adelaine/README.md).
No new hotspot activation or viewer-button qualification is implied by this guide.

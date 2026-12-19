# Adelaine — camera, local display and SSH photo export

Adelaine is a Raspberry Pi Zero 2 W running DietPi with a Logitech C270 USB
camera and a PiSugar Whisplay HAT. It captures one still per second by default (1 Hz), shows the
latest image locally, and serves files over SSH. Grafo is its BLE keyboard.
Gadget provides nearby controls; Krotoa can collect a photo through a brief
hotspot visit. **Lighttpd is disabled.**

## Current state — 15 December 2026, Pacific

Network recovery replaces the old home-only boot logic. Wi-Fi, BLE control,
and Grafo are independent. See the [network repair and test record](../../docs/audits/2026-12-15-network-recovery.md)
for measured results and limits; older receipts describe the earlier build.

## Access and network ownership

Adelaine uses Debian `wpa_supplicant` with `wpa-roam` and DHCP. It scans and
associates with available saved networks normally. Breakdown and Krotoa are
saved credentials, not an allowlist. No custom SSID ranking, profile-disable
rule, fixed client address, or preferred-hotspot polling timer runs.

| Link | Address |
| --- | --- |
| Home | DHCP; last known address `10.0.0.241` on Breakdown |
| Krotoa hotspot | DHCP reservation `10.42.0.199`, gateway `10.42.0.1` |
| Offline | No Wi-Fi address required for camera, display, BLE control or Grafo |

The DHCP server can change a home address. Read the display or `adelaine-net status`.
The private SSH key stays on the workstation:

```sh
ssh -i ~/.ssh/id_adelaine -o IdentitiesOnly=yes root@10.0.0.241
```

Dropbear supports command execution and tar-over-SSH deployment; an SFTP server
is not required. Krotoa retains its separate restricted photo-export key.

On Adelaine:

```sh
make -C /scripts wifi          # all currently visible SSIDs, including unsaved
make -C /scripts wifi-saved    # remembered credentials, shown separately
make -C /scripts wifi-auto     # scan and resume normal saved-network selection
make -C /scripts grafo         # reconnect the saved keyboard, verify actual state
dietpi-config                 # interactive entry of a new network's credentials
adelaine-net connect 'SSID'    # select an available saved network
```

Credentials are in root-only `/etc/wpa_supplicant/wpa_supplicant.conf`.
`/etc/network/interfaces.d/wlan0.conf` contains a manual `wpa-roam` interface
and a default DHCP stanza. Debian's action handler renews addressing when the
association changes. Do not run DietPi's gateway-ping watchdog alongside it:
that monitor interrupted roaming and deliberately offline operation during testing.
`dietpi-wifi-monitor.service`, `adelaine-wifi-boot.service` and
`krotoa-prefer-hotspot.timer` are disabled. `CONFIG_WIFI_MONITOR=0` preserves this
choice through DietPi's settings.

Explicit `home` and `hotspot` BLE commands remain convenient aliases. A bounded
photo visit remembers the actual prior SSID and attempts to return to it. If it
has disappeared, ordinary roaming resumes. A visit begun while disconnected
returns to disconnected. Krotoa's hotspot remains optional and on demand; saving
its credentials on Adelaine does not turn the phone's AP on.

## Capture and storage

FFmpeg is the capture/processing tool; JPEG is the stored image format. They
are not alternatives. The worker keeps the C270 stream open, warms it up, and re-encodes selected
frames to compatible JPEGs. Default output is 640×480 at **1 Hz**, configured
by `capture_interval=1` in `/etc/adelaine.conf`. Intervals are whole seconds
from 1 to 3600. A longer interval saves fewer files; it does not close the USB
camera between frames. Stop capture explicitly to release the camera.

The former minute-based capture timer is disabled. `adelaine-camera-worker`
runs under `adelaine-camera.service`, stages complete files in `.frames`, then
publishes numbered images and their counters. The live 1 Hz check saved four
frames in four seconds; this is a short functional check, not an endurance test.

| Path | Purpose |
| --- | --- |
| `/var/lib/adelaine/images/NUMBER.jpg` | Completed numbered photographs |
| `/var/lib/adelaine/latest_id` | Newest completed image number |
| `/var/lib/adelaine/next_id` | Counter for the next capture |
| `/var/lib/adelaine/latest.jpg` | Symlink to the latest completed photograph |
| `/var/lib/adelaine/camera_state` | Camera presence status |
| `/etc/adelaine.conf` | LED preference, capture interval and optional device/dimensions |

Capture uses a lock and renames a completed temporary image before publishing
its id. A photo request retrieves that completed image; it does not ask for a
fresh exposure. Removing the camera does not erase existing photographs.

The **current still-capture scripts do not implement automatic retention or
motion detection**. Earlier video-rotation plans are not proof of a JPEG
cleanup policy. Monitor `df -h /var/lib/adelaine` and archive completed files
before storage fills. Do not delete counters or the current image as a generic
cleanup step. No bulk offload runs as part of a Krotoa photo request.

## Services and local commands

| Unit | Role |
| --- | --- |
| `adelaine-camera.path` / `.service` | Detect the camera and run the continuous stream worker |
| `adelaine-capture.timer` / `.service` | Legacy one-shot capture; disabled during migration |
| `adelaine-display.service` | Whisplay image/status view and local shell |
| `adelaine-grafo.service` / `.timer` | Verify Grafo and retry every 20 seconds, without Wi-Fi dependencies |
| `adelaine-ble.service` | Nearby control interface |
| `adelaine-bluetooth-ready.service` / `adelaine-boot.service` | Power Bluetooth and start BLE/Grafo independently of Wi-Fi |
| `adelaine-visit.service` | Bounded Krotoa visit with return cleanup |

On Adelaine as root:

```sh
# Read-only status:
adelaine-net status
adelaine-ctl status
systemctl is-active adelaine-camera.service adelaine-display.service adelaine-ble.service
journalctl -u adelaine-camera.service -n 30 --no-pager

# Explicit device controls (also available from Gadget):
adelaine-ctl device-status
adelaine-ctl screen-toggle
adelaine-ctl grafo-connect
adelaine-ctl camera-stop
adelaine-ctl camera-interval 1
adelaine-ctl camera-start

# Other explicit changes, when wanted:
adelaine-led off
adelaine-net connect home
# adelaine-net disconnect             # drops Wi-Fi; use BLE to reconnect
```

`camera_led=off` in `/etc/adelaine.conf` is reapplied at boot/capture. Run
`adelaine-led` after editing it. Changing this setting does not stop recording.

Camera stop disables the camera path as well as stopping the worker, so it
stays stopped across reboot. Start re-enables it. Changing the saved interval
does not start a stopped camera; a running camera restarts at the new interval.
A full fleet deployment enables capture again. Existing photographs are retained.

## SSH photo interface

The installed helper is `/usr/local/sbin/adelaine-export`:

| Command | Result |
| --- | --- |
| `info` | JSON: image id, bytes, SHA-256, capture timestamp |
| `image NUMBER` | That JPEG's exact bytes on stdout |
| `return TOKEN` | End the matching temporary visit asynchronously |

Normal operator SSH can run the helper by its full path. Krotoa's dedicated
key is constrained to this helper as its forced command: its SSH command is
simply `info`, `image NUMBER`, or `return TOKEN`. No arbitrary shell, path,
upload, port forwarding or terminal is granted through that key.

The active host key comes from Dropbear's configured key. On this installation,
the `.pub` sidecar was stale; the installer derives the public portion from
`/etc/dropbear/dropbear_ed25519_host_key` over an already trusted connection.
Do not replace host-key verification with `StrictHostKeyChecking=no`.

## Display and Grafo

Use [Whisplay instructions](whisplay/README.md). Current hardware is the
240×280 ST7789 Whisplay, using the kernel framebuffer path. The old OSOYOO
480×320 panel and `adelaine-display-install` are not the active configuration.

The viewer draws the latest photo and network information directly to the
framebuffer, without X11 or Pygame. Display startup is ordered before Bluetooth
and networking so a missing network need not prevent local feedback. Ctrl+C
is intended to leave the viewer for a shell on tty1; physical-key verification
remains pending. From SSH or that shell, restart the viewer with:

```sh
systemctl restart adelaine-display.service
```

The screen control switches the active-low BCM22 backlight, sends controller
sleep/wake commands, and pauses/resumes the display service, including any
local shell it owns. Camera capture continues.
The off state lasts until screen-on/toggle, display-service restart, or reboot;
it is not a shutdown of the Pi. `pinctrl` must be installed.

A saved pairing is reused; pairing mode is not required on every boot. Grafo
must be awake and available. The reconnect service runs once, not as a constant
scanner. If needed, wake the keyboard and restart `adelaine-grafo.service`.
Use an interactive `bluetoothctl` pairing session for a new/replaced bond;
confirm any passkey on the keyboard, trust the observed address, and save it in
`/etc/adelaine/grafo.conf` as `GRAFO_MAC=...`. Current saved address was
`D1:E0:4C:41:A2:6D`; verify the advertised device rather than assuming a new
keyboard has that address. `adelaine-grafo-pair` is a convenience helper, but
interactive pairing is the fallback for passkey/agent handshake failures.

## Deploy and develop

`fleet/adelaine/deploy.sh` is a **workstation repository script**, not a command
expected in the Pi's root home directory. Run it from the repository root:

```sh
./fleet/adelaine/deploy.sh
```

It transfers scripts/units via SSH, preserves an existing `/etc/adelaine.conf`,
enables the camera/BLE boot stack, and disables lighttpd. It does not select or
change the display overlay. Inspect the script before a fresh-system deployment;
it assumes the runtime tools are already installed.

The runtime uses Bash, Python 3, FFmpeg, BlueZ, Python D-Bus/GLib bindings,
wpa_supplicant tools, iproute2 and systemd. The LED helper uses uvcdynctrl.
Those are device packages, not a reason to run system-wide pip. No new package
was needed for the on-demand transfer work.

For routine changes, edit/version the matching repository source, transfer
only the changed file, and restart only its owning service. Git pull updates
a checkout; it does not automatically update `/usr/local/sbin` or systemd units.
Do not rerun the display installer or reflash the card to update a script.

## Troubleshooting

| Symptom | First check |
| --- | --- |
| No home SSH | Check the screen's SSID/IP; use Gadget BLE `home` if offline |
| No new image | Camera attachment, capture journal, free space, latest id |
| Black/damaged saved image | Decode the JPEG separately; a working USB camera does not prove every saved file is valid |
| White/blank display | Confirm Whisplay overlay and framebuffer identity; do not run the OSOYOO installer |
| Keyboard silent | Wake it, inspect the saved bond and reconnect service; avoid deleting working bonds |
| Stuck hotspot visit | Stop `adelaine-visit.service`, then `adelaine-net connect home` |
| `/media/latest` fails | Expected: lighttpd is retired; use SSH |

See [Krotoa photo requests](../../krotoa/PHOTO_REQUESTS.md) and
[Gadget controls](../../gadget/ADELAINE_CONNECTION_HANDOFF.md). The compact
[handoff](HANDOFF.md) points to these current runbooks rather than duplicating
old network policy.

## Field recovery and local camera tools

See the [repair record](../../docs/audits/2026-12-14-field-recovery.md) for deployed changes, local Makefile commands, backups, verified tests and remaining field checks.


## Overnight capture schedule

From **22:00 to 06:00 America/Los_Angeles**, capture takes one warmed JPEG in
each hour slot. FFmpeg exits after that image and closes the camera; the capture
worker waits until the next hour without polling. At 06:00 the configured daytime
`capture_interval` resumes (default one second). A restart within the same hour
does not take a duplicate overnight shot. The Pi itself stays awake for Bluetooth,
SSH and the keyboard; this is camera idle, not whole-system suspend.

Settings are in `/etc/adelaine.conf`: `night_capture=on`, `night_start_hour=22`,
`night_end_hour=6`, and `capture_timezone=America/Los_Angeles`. Restart
`adelaine-camera.service` after editing. `make camera-schedule` shows the settings,
current capture state and next wake, and `make camera-test` respects overnight
sleep instead of reporting a false camera failure.


## Manual Brio development mode — 16 December 2026

The live device now uses C.UTF-8 and UTC. Automatic capture's timer and path unit
are disabled, and `night_capture=off`. The earlier overnight schedule is retained
in the code but is not enabled. Both C270 and Brio are supported by selecting USB
video-capture interfaces rather than a C270-only product ID. If several valid
interfaces exist, set `video_device` explicitly; metadata/codec nodes are rejected.

`make photo` captures a warmed still, publishes it using the shared capture lock
and numbered-image counter, wakes the screen, and signals an immediate redraw.
Ctrl+Enter triggers the same operation while the local photo viewer is running.
It deliberately does not intercept the terminal after Ctrl+C. The shortcut
listener reads keyboard events without grabbing the device and requires no Wi-Fi.
Its service is `adelaine-photo-keys.service`. Physical chord confirmation remains
pending; a Brio capture and decode succeeded as image 13567 during deployment.

Deployment backup: `/var/backups/adelaine-manual-20261216.dVbPyG`. The old full
installer enables automatic capture; do not run it to update this manual setup.
Use targeted updates until the split-system installation plan is implemented.

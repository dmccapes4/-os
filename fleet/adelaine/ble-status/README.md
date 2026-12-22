# BLE status for the replacement Adelaine

New device: Armbian 26.11.3 / Ubuntu resolute, kernel 6.18.65 aarch64.
SSH: root@10.0.0.241, current hostname rpizero2w. Password is not stored here.
BLE public address observed at qualification: B8:27:EB:0B:38:78.

The user approved standard Bluetooth packages. BlueZ 5.85 and Python D-Bus/GLib
bindings were available when deployment completed. An unrelated concurrent apt
operation held the package lock; our apt install returned without changing that
operation. No package lock was removed or process killed.

Deploy only the existing bin/adelaine-ble-agent and the service in this directory.
This does not deploy the legacy DietPi camera, display or network recovery stack.

## Camera extension

### Concurrency hardening awaiting device deployment

The operator reports that failed BLE capture/retrieval can coincide with
Adelaine crashing and the camera returning to its USB mode-selection screen.
Whether the Pi reboots, the camera alone resets, or the USB link drops is not
yet established. The devices are in Napa and the workstation is in Davis;
the installed Pouch LTE relay exposes photo actions, not remote journals or a
maintenance shell. These source changes are **not installed on the field
devices**, and do not establish a crash fix:

- Camera replies are kept separately for each BlueZ `device` path, including
  offset reads. Another client's image chunks or capture result cannot replace
  that peer's reply. This camera protocol uses explicit `ReadValue` responses;
  peer-specific data is not broadcast through shared notifications.
- At most four camera command workers can run, with one pending command per
  peer and sixteen cached peer responses. Busy requests are explicitly refused
  before execution. Worker exceptions produce a logged error and release the
  slot; reply updates return to the GLib thread.
- Only one BLE-triggered physical capture runs at a time. Another capture is
  refused immediately, rather than queued to execute after its caller gives up.
  Stored-image reads can proceed during that capture. Only one uncached
  thumbnail encoder runs at a time; cached reads remain available.
- Status adds `boot`, `uptime_s` and `usb_video_interfaces`, read from procfs
  and sysfs without opening or resetting the camera. `mode=camera` continues
  to identify the BLE service surface, not the camera's selected USB mode.
  Interface enumeration alone still does not prove frames can be captured.

The capture guard coordinates BLE requests only. Coordination with timed
capture still belongs to the installed native capture utility/worker, which
has not been inspected during this incident. Do not replace that Armbian
worker with the historical DietPi implementation to install these changes.
The narrow installer now includes `command_dispatch.py`; when copying an
explicit source manifest, include it and all three `tests/test_ble_*.py` files.
Twenty-five server tests pass, including concurrent clients, bounded work,
capture non-replay, stored reads during capture and real thumbnail generation.
D-Bus routing tests use binding substitutes; native BlueZ/device qualification
and a timed-capture overlap test remain required.

Thumbnail commands are `thumbnail-info [ID]` and
`thumbnail-chunk ID OFFSET [SIZE]`. They return one cached JPEG fitted within
320×240 (no enlargement), made from the stored original with the existing
FFmpeg installation. The thumbnail cache is `/var/lib/adelaine/thumbnails/`;
only a complete generated file is published. Full-image commands and originals
are unchanged. Each variant has its own byte count and SHA-256, and chunk
requests stay pinned to that variant and numeric ID.

`image-list [BEFORE_ID]` lists at most 16 nonempty regular stored-image IDs in
descending order, with a `more=0/1` flag. The response is bounded to fit the
status characteristic. Use the last ID as the exclusive cursor for another
page. Listing does not read or transmit image contents or generate thumbnails.
On Gadget these are `make thumbnail`, `make capture-thumbnail`, and `make photos`.

The owner requested direct Gadget → Adelaine camera commands and image retrieval
over BLE, without SSH or a shared network. `camera_commands.py` adds that narrow
surface when `ADELAINE_BLE_CAMERA_ONLY=1`; `camera.conf` explicitly opts into it.
The initial status-only service remains the default until that drop-in is installed.

From this directory in a complete repository checkout on Adelaine:

```sh
make help
make test
make install-camera  # root, on the existing Armbian camera installation
make status
```

The installer updates only the BLE agent/module/drop-in. It does not install the
legacy capture stack, alter camera schedules or change Wi-Fi. Its prerequisite
is the working native `/usr/local/sbin/adelaine-device capture` command and
`/var/lib/adelaine/images/`. Keep its existing implementation on this Armbian
image; do not overwrite it with the older DietPi deployment script.

Commands are `status`, `capture`, `image-info [ID]` and
`image-chunk ID OFFSET [SIZE]`. Capture calls the local capture utility once;
failure or failure to publish a new stored image returns an error. Image info
pins a numeric ID, byte count and SHA-256. Chunks are at most 240 bytes, base64
encoded with an exact offset and end marker. Numbered regular files are
exported; arbitrary paths, symlinks, shell commands and network configuration
are rejected. This camera surface uses the existing unauthenticated GATT
service; it is not an authenticated fleet terminal or an access-control change.

The Gadget client verifies the complete image before publishing it to disk and
never replays a timed-out capture. Tests pass for immutable IDs, bounds, symlink
rejection, visible capture failures and preservation of existing files on a
corrupt transfer. The extension is installed on the replacement Adelaine;
`systemctl show adelaine-ble -p Environment` confirms CAMERA_ONLY=1 and
STATUS_ONLY=0. Gadget retrieved image 284 directly over BLE: 20,027 bytes,
SHA-256 `b49b9081e09d75985711ce61d2e7b1fccb764a07e3dbf4bb90b76c04ccc8b1a0`,
in about 27 seconds. The native camera worker prints the exact captured path;
the BLE response uses that ID even if scheduled capture advances latest_id.
When USB device `349c:3601` (“HD video”) exposed only mass storage, capture
returned `UVC capture device absent`. Selecting PC-camera mode exposed UVC
interfaces and new photos were published. USB enumeration alone does not
establish camera readiness.

Gadget displays both bytes and KiB: 55,965 bytes is one 54.7 KiB JPEG (image 285),
not 55 MB or all stored images. Its updated client reconnects interrupted image
reads at the same pinned ID/offset, with two reconnect attempts per request.
Characteristic-read errors retain the actual Bluetooth error text. Status-read
retries do not repeat the command write, especially capture. If capture's result
cannot be confirmed, it reports that uncertainty and suggests `make latest`
instead of taking another photo automatically.

Live recovery test: Gadget retrieved all 55,965 bytes of image 285 after its
test Bluetooth process was deliberately terminated at 480 bytes. Reconnection
continued at the same ID/offset and SHA-256 matched Adelaine's original:
`c18f5e4296d2cc5327ca5c0cc14936896312fbb51b7113d18635a1c7bd54e2e2`.
An earlier transfer of image 293 reached 61,920 of 75,728 bytes before both
SSH and BLE disappeared; Adelaine's next boot log confirmed a reboot. The
client reported failure rather than publishing that partial file.

Manual-capture qualification remains incomplete: a later test submitted capture
once and exercised an invalid characteristic read, then the BLE client process
closed while Adelaine also stopped answering SSH. Gadget reported an unknown
capture result without resubmitting capture. The successful stored-image test
does not establish successful camera capture. Whether Grafo reconnection
attempts contributed to the radio failures is unproven.

A subsequent capture returned a definite local 20-second frame timeout over
BLE. The module now preserves full local capture errors in the service journal
and sends a short, readable frame-timeout response instead of the truncated tail
of FFmpeg's arguments. A timeout of the complete capture utility is explicitly
reported as an unknown result. Neither case repeats capture. Standalone first-
frame tests failed at both 1280×720 and 640×480, alongside kernel USB-controller
`dwc2_hc_halt() Channel can't be halted` errors; new camera capture is unresolved.

The base unit sets ADELAINE_BLE_STATUS_ONLY=1. Without the camera drop-in, that
mode accepts status, device-status,
and ping; other commands receive an explicit rejection. Status reports hostname
and global IPv4 addresses. BLE access is unauthenticated for this limited status
surface; it does not grant SSH, arbitrary execution, or camera control.
The default legacy agent behavior is unchanged for other deployments.

Installed paths:
- /usr/local/sbin/adelaine-ble-agent
- /etc/systemd/system/adelaine-ble.service
- /root/adelaine-ble-source/ (deployed source)

Enable with systemctl daemon-reload and systemctl enable --now bluetooth
adelaine-ble. Service startup powers the radio and registers the GATT service
and advertisement as adelaine. It has no network-online or Wi-Fi dependency.

Gadget client: gadget/kali/gadget-adelaine, using the shared explicit-LE transport
in gadget/handheld/scripts/adelaine_le.py. Its address file is
/etc/gadget/adelaine.address. Gadget menu, Makefile and gadget-utility expose it.

Verified: registered GATT application and advertisement in the server journal;
Gadget performed a BLE command/read exchange and received
`ok status host=rpizero2w ip=10.0.0.241`. Source tests cover the status reply and
rejection of remote control commands in status-only mode. Full power-cycle
qualification of this new service has not been performed.

Diagnostics: systemctl status adelaine-ble; journalctl -u adelaine-ble -b.
Disable: systemctl disable --now adelaine-ble. Existing Wi-Fi, SSH, camera and
other installed components are left managed by their existing setup.

The initial Gadget connection uses three attempts with a 10-second connect
timeout each, before sending a command. Read-only transfer recovery is bounded
separately as described above. Existing legacy transport callers keep their prior
defaults. Simultaneous live Grafo keyboard and Adelaine links remain unqualified.

# Remaining fleet photo testing

Status: 22 December 2026 UTC. This is a handoff for the additional testing still
required, not a statement that every camera/radio path is qualified.

## What passed on real devices

- Adelaine generated a cached 320×180 JPEG thumbnail of stored image 285:
  **4,897 bytes**, versus its **55,965-byte** original.
- Kangaroo Pouch retrieved that thumbnail over BLE with checksum verification
  and recovered interrupted reads at the same image ID and byte offset.
- Pouch uploaded those bytes over its Verizon LTE connection. Routing selected
  `qmapmux0.0`, not USB or a hotspot. The inbox recorded source
  `kangaroo-pouch` and validated the JPEG dimensions.
- The **complete automatic path subsequently passed**: authenticated HTTPS
  request → Pouch's LTE listener → Adelaine BLE thumbnail retrieval → HTTPS
  upload → completion acknowledgement. Request
  `aab8fdbbdf0a1d7b633187b172794592` completed in **11.6 seconds**.
- That request returned photo SHA-256
  `3d1c810ccb4901cad9494436c65f01cc235a0c9673a51066327295a446e8fb31`.
  It matches the received/uploaded thumbnail.
- A subsequent full-original request also passed through the public LTE/BLE
  relay: `af84398a550384b921a5df1c450301ae`, `latest` pinned to image 285,
  completed in **54.6 seconds**. The workstation downloaded and verified the
  **55,965-byte, 1280×720 JPEG**, SHA-256
  `c18f5e4296d2cc5327ca5c0cc14936896312fbb51b7113d18635a1c7bd54e2e2`.
  This was one existing original, not a fresh capture or all stored images.
- After the reported resets, read-only catalog request
  `6058a343e9dcc834768f6439b8fbd0ca` completed through Pouch and Adelaine BLE
  in **8.1 seconds**, returning IDs 349 through 334 and `more=true`. This
  establishes reachability and one live catalog page, not when those photos
  were captured or successful pagination across multiple pages.
- The initial successful BLE diagnostic temporarily paused Adelaine Wi-Fi with
  an automatic restoration timer. SSH returned afterward; the later automatic
  request completed after restoration. This is one successful run, not radio
  coexistence or endurance qualification.
- Pouch's relay is installed, enabled for boot and running as `kangaroo`.
  Cellular autoconnect is enabled on the existing profile; its APN was preserved.
  `systemd-timesyncd` is installed, active and reported `NTPSynchronized=yes`.
- Source tests passed for thumbnail dimensions/cache integrity, paginated IDs,
  transfer checksums, capture non-replay, upload retry, separate request queues
  and typed request validation.

The verified public API is **`https://krotoa.dylanmccapes.systems/photos`**.
Pouch requests use **`/photos/pouch/requests`**. The proposed
`adelaine.dylanmccapes.systems/media` address was not configured or verified.

## Highest-priority tests before relying on new capture

### 1. Qualify the replacement camera

The operator has named the current camera **`wedjat`**. They report that BLE
capture/retrieval failures can coincide with Adelaine crashing and Wedjat
returning to its USB mode-selection screen. Timed-capture overlap is a
hypothesis, not a confirmed cause. Avoid additional capture requests solely
to reproduce the failure while the devices are unattended in Napa.

The current LTE photo relay has no remote log/maintenance action. On the next
maintenance connection, retain the installed native capture scripts and
service definitions, then inspect current/prior-boot journals for camera,
USB/dwc2, OOM, watchdog and power/undervoltage events. Record the Pi boot ID
and uptime before/after an intentional test so a host reboot can be separated
from a camera or USB reset. Do not infer a Pi reboot merely from a BLE timeout
or a camera mode-selection screen. Persistent previous-boot logs may not be
available; collect what remains before another reboot.

The [BLE source hardening](../adelaine/ble-status/README.md#concurrency-hardening-awaiting-device-deployment)
adds bounded work, per-peer replies, nonqueued concurrent capture rejection
and boot/USB status fields. It is tested in source but **not deployed** to
Adelaine. It does not establish timer/worker exclusion or fix USB/power faults.
After native deployment, test simultaneous Gadget/Pouch image reads, capture
with another client's stored-image read, and one intentional capture near a
scheduled tick while retaining logs and exact new image IDs.

Field request `9451d6c8f72401e7d275d5df6dcd262b` submitted `capture`
once over the public Pouch queue and returned
`err capture UVC capture device absent` in about 8.6 seconds. This establishes
a fresh LTE request/response through Pouch and Adelaine BLE, but it produced
no verified new photo. The error alone does not distinguish storage mode,
the camera's USB selection screen, a disconnected camera, or a driver failure.

Operator photographs identify PCB marking `MINI-109LCD VER2.1`. The supplied
manual describes a USB selection screen: Mode cycles Memory / PC Cam / Video,
and Power/Shutter confirms the selection. The
[QingTeng/Mikona 109 product page](https://www.mikona-tech.com/e/action/ShowInfo.php?classid=7&id=3)
closely matches the manual's display, lens, formats and specification wording;
this is a likely OEM family, not proof of the exact processor or firmware.
The processor marking is not legible enough in the photographs to identify
reliably. Historical USB identity `349c:3601` must be checked against the
currently attached camera before using it as an identifier.

Later photographs of camera hardware with the operator in Davis show processor
marking `3602C12` / `AS067HHA`, an eight-pin `MengXW ME25L32AM1G` marking,
and a display flex ending `096002H13-V0`. These are observed markings; an exact
processor datasheet/USB mode-control protocol has not been located. Do not
assume that an HX3602-labelled product listing establishes the exact chip or
that a donor board is identical to Wedjat in Napa. Compare the complete donor
and recipient flex identifiers, pin orientation and electrical pinout before
a display swap; the pictured 13-contact display flex is directly soldered.
The metal `32.768` part appears to be a clock crystal, with frequency units
unconfirmed. A Nordic ShockBurst radio has not been identified in these photos.
The round perforated capsule and opened round component are consistent with
an electret microphone. FCC interference boilerplate alone does not identify
a wireless interface.

No host-issued USB mode-switch command has been verified. The manual documents
button selection, which does not establish whether a vendor USB command also
exists. Capture the current descriptors in each manually selected mode before
implementing automatic switching. Do not reuse firmware addresses or vendor
commands from the different `349c:3301` HX3302B/X9S camera merely because its
vendor ID or generic serial string resembles earlier observations. A possible
hardware alternative is isolated emulation of Mode and Power/Shutter presses;
button wiring and logic levels still need measurement before a circuit is
designed or connected.

The remote-hotspot proposal needs two independently available paths: a way to
instruct Pouch over LTE, and a maintenance connection carried back over LTE
once Adelaine joins its local AP. The deployed Pouch photo action allowlist
does not contain hotspot or maintenance operations, so a server-only change
cannot activate them. The [hotspot helper source](../reef/console/README.md#on-demand-lte-hotspot)
now preserves LTE on AP stop/startup failure, preventing those operations from
disconnecting the relay. That correction passed six source tests but is not
installed on the phone. Do not invoke the old Krotoa request queue as a
substitute for a verified Pouch maintenance command.

The operator changed cameras at the end of this session. The successful
thumbnail above came from an existing photo, **not a new capture with the
replacement camera**. The previous camera exposed USB storage at times and,
even in UVC mode, later delivered no frames; FFmpeg timed out and the kernel
logged `dwc2_hc_halt() Channel can't be halted`.

On Adelaine, identify the new USB device and capture node, then confirm its
supported format/resolution against `/etc/adelaine.conf`. Test one native
capture using `/usr/local/sbin/adelaine-device capture`. A pass requires:

- exactly one newly published image path/ID from that invocation;
- a valid nonempty JPEG showing the current scene, rather than an old photo;
- correct latest-image publication and Whisplay display;
- no frame timeout or repeating USB-controller errors in the journal.

Preserve the selected camera interval, overnight settings, timezone and locale.
Do not replace the native Armbian camera stack with the legacy DietPi installer
or hide a frame failure by blindly increasing timeouts.

Then intentionally test one remote capture from the workstation:

```sh
.venv/bin/python fleet/pouch-photos/request.py capture --thumbnail
```

Confirm the response and upload name the photo produced by that capture, even
if a scheduled capture advances `latest_id` in the meantime. If the result is
unknown, inspect state/latest first; do not blindly resubmit capture.

### 2. Complete Gadget deployment and physical menu checks

The thumbnail/menu source is committed. Gadget was not reachable for its final
source update, so its installed thumbnail utility and controller UX still need
verification. Use Gadget's current verified SSH address and update the source
manifest before running its native tests and `make install-tools`. This target
updates utilities without restarting the working console keyboard.

On Gadget:

```sh
make thumbnail
make photos
gadget-adelaine thumbnail --id 285
gadget-adelaine list --before 285
```

Check D-pad selection, START to enter and SELECT to go back. The saved preview
must be under `~/adelaine-images/thumbnails/`, fit within 320×240 and leave the
original under `~/adelaine-images/` intact. Check visible errors/nonzero status
when Adelaine is unavailable. Test `make capture-thumbnail` only after the new
camera passes the capture test above.

### 3. Test browsing and full-size photos through the complete relay

From the workstation, with Pouch on LTE:

```sh
.venv/bin/python fleet/pouch-photos/request.py list
.venv/bin/python fleet/pouch-photos/request.py list --before LAST_ID
.venv/bin/python fleet/pouch-photos/request.py thumbnail --id CHOSEN_ID
.venv/bin/python fleet/pouch-photos/request.py latest --id CHOSEN_ID
```

Substitute numeric IDs from the preceding catalog. Verify descending pages of
at most 16 IDs, correct `more` flags, and no duplicate IDs across pages. Empty
files and symlinks must be excluded. Verify the chosen thumbnail/original is
the requested photo and that the final downloaded bytes match the returned
SHA-256. Full-size Pouch relay transfer passed once for image 285 as recorded
above; live paginated browsing and full retrieval of a newly captured photo
still need end-to-end device tests.

## Boot, independence and radio reliability

1. Cold-boot Pouch on battery without USB. Confirm cellular autoconnect, valid
   time, verified HTTPS and an active `pouch-photos.service`. Send a request
   from a separate internet-connected machine. Reconnecting USB must not be
   necessary for LTE, BLE or the relay.
2. Boot Adelaine outside saved Wi-Fi coverage. Verify camera/display and BLE
   register independently; Pouch must retrieve a stored thumbnail without a
   hotspot or shared LAN. Check Grafo reconnects without Wi-Fi as well.
3. Repeat a bounded set of stored-thumbnail/catalog requests with Adelaine
   Wi-Fi both connected and disconnected. Record latency, retries and failures.
   Earlier attempts failed with HCI `Connection Failed to be Established`
   (`0x3e`) or ATT read errors; one later successful request does not establish
   their cause or an endurance fix. Do not make disabling Wi-Fi a permanent
   workaround without an explicit design decision.
4. Test Grafo typing while a photo transfer is active, then test Gadget and
   Pouch accessing Adelaine. Simultaneous keyboard/camera links and multiple
   camera clients remain unqualified. Record whether failures are in link
   establishment, GATT discovery, command response or file transfer.
5. Check the hotspot remains off during normal relay operation. Measure idle
   LTE waiting and several photo requests on battery; heartbeat power cost,
   field range and day-long operation have not been measured.

## Interrupted operation and restart tests

These behaviors have source tests; they still need controlled device tests:

| Interruption | Required result |
| --- | --- |
| LTE drops during upload | Retry the same verified local JPEG; take no new photo. |
| BLE drops during download | Resume the same ID/variant/offset, or return an explicit bounded failure. Never publish an unchecked partial JPEG. |
| Service restarts after capture was submitted but before its ID was confirmed | Report an unknown capture result; do not submit capture again. |
| Service restarts after a capture ID was confirmed | Resume retrieval of that stored ID; do not capture again. |
| Service stops normally during a BLE request | Close its owned BLE link and retain recovery state; leave other peers' connections alone. |
| Upload succeeds but acknowledgement is interrupted | Reuse inbox checksum deduplication and acknowledge; no new camera visit. |
| Request expires or is malformed | Fail explicitly; no camera or arbitrary command execution. |
| Stored download changes before upload | Refuse the checksum mismatch. |

Start with controlled service/network interruptions. Review the private
`/var/lib/pouch-photos/pending.json` and `last-result.json` to distinguish an
unconfirmed capture from an uploaded result. Keep authentication tokens out of
logs, screenshots and Git.

## Evidence to retain

For each live test record the request ID, action/selected image ID, thumbnail or
original, byte count, SHA-256, elapsed time, result, and whether USB/Wi-Fi were
present. Useful phone checks:

```sh
journalctl -u pouch-photos -n 50
ip route get 1.1.1.1
timedatectl show -p NTPSynchronized
```

On Adelaine inspect `journalctl -u adelaine-ble`, the native camera journal and
kernel USB/Bluetooth errors. Keep full private diagnostics locally; commit
small redacted result summaries rather than OS images or token-bearing files.

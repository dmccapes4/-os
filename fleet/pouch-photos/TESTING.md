# Remaining fleet photo testing

Status: 21 December 2026. This is a handoff for the additional testing still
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
SHA-256. Full-size Pouch relay transfer and live paginated browsing have not yet
passed an end-to-end device test.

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

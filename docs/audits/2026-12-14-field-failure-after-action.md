# After-action report: Adelaine, Gadget and Krotoa field failure

Prepared 14 December 2026, Pacific. Status: failures investigated; **not repaired or requalified by this audit**.

## Outcome and accountability

The system did not meet its basic operating contract. Gadget could not reliably provide local terminal input, network setup or Adelaine BLE control. Krotoa could not supply its hotspot. Adelaine did not capture usable new images during the reported attempt, even though the operator photographed the kernel detecting the C270 webcam. Recovery depended on other devices and workstation access precisely when those paths were unavailable.

The implementation and readiness claims were inadequate. I accepted partial SSH/service checks as evidence of a usable system, left a known BLE failure unresolved, and did not qualify the final combination through the controls the operator would actually have away from home. The operator should not have had to discover these defects at a gas station. No evidence reviewed establishes deliberate sabotage; there is concrete evidence of defective integration, incomplete recovery paths and overstated verification.

This report supplements the [earlier change audit](2026-12-14-device-change-audit.md), which records recent deployments, photo deletion and backup locations. Unlike that earlier audit, the present investigation reached all three devices. No device configuration, passwords, network associations, camera services or firmware were changed during these checks. Reading status over SSH does create normal access logs and momentary load.

## Evidence and limits

Evidence consists of the operator's 14 photographs in `fleet/IMG_2200.jpg` through `IMG_2213.jpg`, the current repository files, selected deployed files and read-only SSH inspection. Device clocks disagree and have jumped; their displayed times are not a reliable common incident timeline. Source findings are distinguished below from reproduced state and unresolved historical causes.

| Evidence | What it establishes |
| --- | --- |
| [IMG_2200](../../fleet/IMG_2200.jpg) | Bluetooth screen initially has no cached peripherals. |
| [IMG_2201](../../fleet/IMG_2201.jpg) | Gadget reports Wi-Fi unassociated, no default route, radios unblocked and failed `gpi-bluetooth-boot.service`. Storage is not full. |
| [IMG_2203](../../fleet/IMG_2203.jpg), [IMG_2205](../../fleet/IMG_2205.jpg) | Adelaine is discoverable, but Gadget's Bluetooth action displays `sudo: a password is required`. Discovery is not successful control. |
| [IMG_2206](../../fleet/IMG_2206.jpg), [IMG_2207](../../fleet/IMG_2207.jpg) | The custom keyboard and unsuccessful sudo interaction are visible. |
| [IMG_2208](../../fleet/IMG_2208.jpg) | Krotoa terminal and unsuccessful manual networking attempts are visible. The pictured daemon invocations alone do not establish terminal-wide output redirection. |
| [IMG_2209](../../fleet/IMG_2209.jpg) | `adelaine_recover` fails with an uncaught `BleakError`: command characteristic `a1e10002-ade1-4000-8000-00000000ade1` was not found. |
| [IMG_2212](../../fleet/IMG_2212.jpg) | Kernel detects `C270 HD WEBCAM`, USB `046d:0825`, and binds `uvcvideo`. This supports the operator's account of camera detection. |
| [IMG_2202](../../fleet/IMG_2202.jpg), [IMG_2210](../../fleet/IMG_2210.jpg), [IMG_2213](../../fleet/IMG_2213.jpg) | Adelaine displays “Waiting for camera.” This message does not identify the failing capture stage. |
| [IMG_2204](../../fleet/IMG_2204.jpg), [IMG_2211](../../fleet/IMG_2211.jpg) | Local terminal/system output is visible on Whisplay; these do not establish camera capture success. |

The photographs are original evidence and were not changed. No passwords, SSH private keys or Wi-Fi secrets were read for this report.

## 1. Gadget: authorization blocked ordinary device operations

**Confirmed in source, deployed code and photographs.** In [wifi_nm.py](../../gadget/handheld/menu/wifi_nm.py), `privilege_wrap()` adds `sudo -n` for non-root users. `apply_commands()` requests this wrapper for Wi-Fi changes. In [system_ops.py](../../gadget/handheld/menu/system_ops.py), Bluetooth trust/pair/connect and saved mobile-hotspot activation also request it.

`-n` forbids a password prompt. The menu neither asks for the requested gamepad sequence nor provides an alternative authentication flow. A correct password cannot help when the action refuses to ask for it. Membership in the `sudo` group is not passwordless authorization. Gadget's live user `dylan` belongs to `sudo`, `bluetooth` and `netdev`; this was not simply an omitted Bluetooth group membership.

Read-only `nmcli general permissions` from the SSH session showed mixed `auth`/`no` authorization, including `network-control=auth` and `settings.modify.system=no`. An SSH session's policy result is not necessarily identical to an active local session, but neither it nor the code supports assuming unrestricted access. Ordinary NetworkManager use can be delegated through its authorization policy; forcing every change through noninteractive sudo without supplying that authorization created the observed barrier.

The mobile-link activation path uses the same wrapper. The source explicitly includes the saved iPhone hotspot in its network list; I found no evidence here of an intentional IPv6-specific block or a deliberate home-network-only restriction. The privilege failure is a concrete explanation for blocked manual activation. The phone profile's exact field state and the separate IPv6 observation have not been reconstructed, so deletion of its credentials or an IPv6 cause must not be asserted.

**Testing failure:** [test_wifi_nm.py](../../gadget/handheld/tests/test_wifi_nm.py) even asserts that `sudo -n` is present. That verifies an implementation choice, not whether a non-root operator can connect. It did not exercise the actual authentication outcome.

## 2. Gadget: the terminal exists, but its input layer is defective

The configured [terminal_session.sh](../../gadget/handheld/pad/terminal_session.sh) launches **xterm and Bash**, with tmux when available. Pygame implements the popup keyboard and other control surfaces, not the terminal emulator itself. Gadget was on its launcher during the live inspection; no active xterm was observed at that moment. The source and photographs establish the terminal design, not a successful interactive test today.

Specific defects in the deployed [osk_popup.py](../../gadget/handheld/pad/osk_popup.py) and [xterm_gamepad.py](../../gadget/handheld/pad/xterm_gamepad.py):

- Comma is absent from both grid layouts and both character wheels. The operator cannot type the chosen comma-separated password with those controls.
- Popup submission is returned as successful only when `state.text.strip()` is nonempty. The caller repeats this check. Consequently, an empty “GO” cannot send Enter after a separate paste has already placed text in the terminal.
- The source maps Start to Enter outside popup/copy mode, but that does not make the popup behavior correct or prove the deployed interaction worked. Physical input/focus was not retested during this audit.
- X is overloaded: when the shell is judged idle and a Makefile binding exists, it invokes that binding; otherwise it pastes. The static “X: Paste” instruction is therefore misleading.
- The popup saves submitted text to shell history without distinguishing a password prompt. Password entry through a generic buffered/history-saving search-style keyboard is an inappropriate design. Existing history contents were not inspected.

No gamepad sequence authentication was found in the inspected launcher, keyboard and permission paths. A literal account password containing button names is not an implementation of button-sequence authentication. Even if a login helper exists elsewhere, these `sudo -n` actions do not invoke it.

The custom keyboard appears to have evolved from the ddgr/search popup and GPi controller controls. That explains the code's structure; it does not justify its suitability as a general shell keyboard. Standard Linux on-screen keyboards exist: Debian supplies [Matchbox Keyboard](https://packages.debian.org/source/bookworm/matchbox-keyboard). A replacement would still need device testing, especially D-pad navigation on Gadget. No new package was installed.

## 3. Gadget: BLE recovery failed before sending its command

**Photographically confirmed.** [adelaine_ble_cmd.py](../../gadget/handheld/scripts/adelaine_ble_cmd.py) discovers a device by matching either its name or service UUID, connects, suppresses notification setup errors, then attempts the command write. When the first write fails, it retries with a response. The second failure escapes to a traceback; `main()` catches only `KeyboardInterrupt`.

The photograph identifies the missing command characteristic, not a missing Python package. Adelaine being visible by name is insufficient proof that its required GATT service is resolved and usable. The helper should validate the command/status characteristics and report the missing stage before attempting control. It also returns success in one branch where a write occurred but final status cannot be read, which can falsely imply completion.

The earlier change audit records that this same missing-characteristic failure was observed before the field attempt and left unresolved. It should have blocked any readiness claim. A mocked missing-characteristic test would catch the unhandled-error behavior; a live GATT round trip is additionally required to establish that the devices can communicate.

Live Gadget also has a failed `gpi-bluetooth-boot.service`: BlueZ returned `org.bluez.Error.Busy` while setting power on. That is a separate boot-readiness failure. It does not by itself prove why the later GATT characteristic was missing. Live Adelaine logs currently show its GATT application and advertisement registering successfully; registration alone is not a verified client transaction.

The Gadget `recover` action starts with a BLE `home` command. When that fails, recovery aborts before subsequent setup. Recovery was thus dependent on the already-failing channel.

## 4. Krotoa: hotspot “on” did not enable the Wi-Fi radio

**Confirmed live state:** cellular profile connected on `qrtr0`; Wi-Fi hardware enabled; NetworkManager Wi-Fi disabled; `wlan0` unavailable; iwd active; rfkill reports neither a hard nor soft WLAN block. `/var/lib/NetworkManager/NetworkManager.state` contains `WirelessEnabled=false`.

`krotoa-hotspot.service` is enabled and running, but its watcher repeatedly fails approximately every five seconds with:

> Connection activation failed: No suitable device found for this connection … mismatching interface name.

The message mentions the unsuitable `qrtr0` candidate. This is not evidence that the AP should use the modem interface; the relevant Wi-Fi interface is unavailable.

Both local and deployed [krotoa-hotspot-ctl](../../krotoa/terminal/krotoa-hotspot-ctl) start/enable the service without issuing `nmcli radio wifi on`. [krotoa-hotspot-watch](../../krotoa/network-rootfs/usr/local/sbin/krotoa-hotspot-watch) also attempts profile activation without enabling Wi-Fi. Thus an explicit “on” request cannot recover from the observed radio-off state. No live repair was attempted, so enabling Wi-Fi has not yet been demonstrated sufficient to fix every possible AP issue.

The controller captures subprocess output. Several return codes are ignored; starting the service is treated as sufficient, and the command returns zero even if its resulting status is OFF. The keyboard's asynchronous action does not turn that failure into a useful displayed error. The watcher logs errors to the journal, but the operator does not see them in the terminal action.

This is a real output/feedback defect. It is not accurate to say every NetworkManager command or the entire terminal is redirected to `/dev/null`: the helper captures and discards details, while the watcher preserves activation errors in its journal. The shutdown trap does explicitly discard output.

There are conflicting power policies. Earlier on-demand work disabled automatic AP startup and restores Wi-Fi off after a request when it was previously off. The manual controller enables persistent service startup; the photo-request path enables Wi-Fi separately. This audit cannot attribute the last write of `WirelessEnabled=false` to a particular invocation. It can establish that the independent manual path fails to normalize that legitimate low-power state. Repeated failed activation also creates avoidable wakeups; battery impact was not measured.

Live processes confirm **xterm + Bash**, with the custom [Pygame touch keyboard](../../krotoa/terminal/krotoa_keyboard.py). The terminal is real; the incomplete controls and hotspot wrapper make it ineffective for recovery. The photo-request BLE-before-AP dependency described in the earlier audit is an additional integration defect, separate from this manual-hotspot failure.

## 5. Adelaine: detection, capture and display were conflated

**Field evidence:** IMG_2212 clearly shows the C270 and `uvcvideo`. “The camera was never detected” is not an adequate explanation for this incident. That image does not show which capture node was assigned, whether FFmpeg opened it, or whether a frame was published. Those are the missing stages to investigate.

**Current live snapshot:** only codec nodes `/dev/video10`, `11`, `12`, `18`, `31` exist; `/dev/video0` is absent. This boot's USB log identifies a Logitech USB Headset (`046d:0a64`), not the C270. `adelaine-camera.path` is enabled and waiting; `adelaine-camera.service` is inactive with no journal entries for this boot. No capture worker was running. These observations explain the current lack of capture, not the earlier photographed detection-and-no-image condition. Only the current boot is available in the journal, so its historical cause remains unproven.

Concrete design weaknesses:

- Both [camera.path](../../fleet/adelaine/systemd/adelaine-camera.path) and [camera.service](../../fleet/adelaine/systemd/adelaine-camera.service) gate on `/dev/video0`. The worker has a configurable device path, but the service gates do not follow it. Camera identity/capture capability is not used to select the device.
- The [display](../../fleet/adelaine/bin/adelaine-display) shows “Waiting for camera” when no stored image is found. It does not distinguish absent hardware, a stopped service, FFmpeg failure, lock contention, publication failure or simply no existing photo.
- `camera_state` currently says `present` although no camera node exists and no worker is running. The [worker](../../fleet/adelaine/bin/adelaine-camera-worker) writes this once near startup; it is not a current health check. `latest_id=4052` and `next_id=4053` likewise do not establish fresh capture.
- The recent conversion to continuous FFmpeg capture changed device and lock ownership. Legacy one-shot capture quietly skips when the lifetime worker lock is held. This needs explicit coordination and visible status.
- The worker reads a 30-fps stream and saves at the selected interval. Increasing the saved-image interval does not by itself reduce camera duty cycle. A low-power claim would require measurement.
- `camera-stop` disables the path unit persistently. That behavior needs to be explicit to the operator. It is not the current observed cause: the path is enabled now.

Local executables **do** exist on Adelaine: `/usr/local/sbin/adelaine-ctl`, `adelaine-device` and `adelaine-camera-worker`. The architecture failure is not that every camera command exists only on Gadget. It is that Adelaine lacks the requested discoverable local Makefile recovery interface and gives insufficient stage-specific diagnostics. No Makefile was found in the checked `/root`, `/scripts` or `/mk` locations, or in the repository's Adelaine implementation.

## 6. Deployment and verification failures

The user explicitly required local Makefile utilities. Gadget has `/scripts/Makefile`; Krotoa has several application Makefiles in the source tree, but no verified unified local recovery surface. Adelaine's essential operations were presented through remote controls rather than a complete local utility entry point. The requirement was not fulfilled consistently.

Source, `/scripts`, home checkouts and root-owned `/opt` installations can differ. The earlier audit records a `radio_deck.py` checkout update without the matching `/opt` update. New controls and service files remain untracked; the checkout also contains accumulated unrelated modifications. Git history therefore does not describe one reproducible deployed release.

The inspected Wi-Fi/BT menu files are tracked and unchanged relative to current HEAD, with last listed changes in `e81f633`; the popup's last listed change is `b17c3ba`. These defects should not all be attributed to the final screen-control patch. They are nevertheless part of the delivered system and should have been caught before declaring it usable. Recent deployment details and backup paths are recorded separately in the earlier audit; no speculative rollback was performed.

There was no final acceptance test performed as the real non-root operator, after reboot, outside the home network, with no workstation rescue session. Green HTTP/DNS checks, registered BLE advertisements, active services and one successful image transfer were allowed to substitute for that test. They do not prove the devices can do their jobs.

## Recovery order and release gates

These are proposed corrective work, **not changes completed by this report**.

1. **Adelaine standalone capture first.** Identify the actual C270 capture node, record FFmpeg's outcome, publish a fresh numbered image, and verify it decodes. Supply local `make help`, `status`, `camera-start`, `camera-stop`, `camera-interval`, `camera-test`, `camera-logs`, `wifi`, `ble` and `screen` operations. Camera capture must not depend on Gadget, Krotoa, the display, BLE or an HTTP server. Validate missing-camera boot followed by hotplug, disconnect/reconnect and reboot.
2. **Restore local input and authorization.** Keep the real terminals; provide reliable Enter even with an empty popup, paste, comma/full punctuation, Tab and Ctrl+C. Stop recording password text through popup history. Implement the agreed button authentication flow or an explicitly agreed alternative, and expose authentication to menu actions. Use narrowly scoped device-control authorization rather than blanket passwordless root. Verify everything as `dylan` with no cached sudo credentials.
3. **Make Krotoa AP control independent and honest.** “On” must enable Wi-Fi, wait for the actual AP/IP state, return failure when it fails and display the underlying error. Separate temporary operation from boot policy. Test the starting state `WirelessEnabled=false`, LTE-only mode and cold boot. Stop rapid endless retry when prerequisites are unavailable; measure idle/battery use before claiming conservation.
4. **Repair BLE as a control transport.** Verify the service and both characteristics, handle missing/failed discovery without traceback, require final acknowledgment, and report failure distinctly. A failed BLE link must not disable local camera recovery or the phone's independent hotspot operation.
5. **Publish one reproducible device release.** Record deployed file hashes and versions; ensure all entry points use the same files; retain relevant failure logs across reboot with bounded storage. Commit only reviewed changes and maintain an explicit rollback manifest.
6. **Run the actual field scenario.** Cold boot away from home; join the operator's saved phone hotspot and a new SSID using device controls; start Krotoa's AP from radio-off; capture on Adelaine without Gadget; then exercise BLE command, SSH retrieval and return-home behavior. No hidden root SSH intervention during the acceptance run.

Unit tests should cover missing punctuation, empty Enter submission, authorization rejection, missing GATT characteristics, incomplete acknowledgments and hotspot-start failure. Device tests must cover focus/buttons, policy/session authorization, radio startup, USB hotplug and fresh image publication. A passing helper test or an active service is not the release criterion; the operator completing each device's primary job is.

## Subsequent recovery

The authorized repairs and later live findings are recorded separately in [Field recovery](2026-12-14-field-recovery.md). That record includes the camera ID collision found after C270 reconnection, BLE long-read bug, Wi-Fi wake-up race, deployed fixes and remaining acceptance tests. The pre-repair observations above are retained as the incident record.

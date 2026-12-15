# Field recovery: Adelaine, Gadget and Krotoa

This follows the [after-action report](2026-12-14-field-failure-after-action.md). Repairs were developed on December 14 Pacific time; device logs may show December 15 UTC. The earlier report describes the pre-repair snapshot. These are subsequent observations, not a claim that the field incident has been fully reproduced.

## Confirmed causes and repairs

### Adelaine

The live connection initially enumerated a Logitech headset (046d:0a64). After the cable/adapter correction it enumerated the C270 (046d:0825). This explains the initial live snapshot, **not** the earlier field photograph showing a detected camera.

With the camera connected, the worker exposed a separate actual software failure: `refusing to overwrite completed photo 4053`. A staged photo and stale next-ID collided with an already published file, causing a restart loop. Recovery now preserves the existing image, publishes the staged image under a new ID, and reconciles the counter with stored files before capture starts. No existing photos were deleted.

Camera selection now checks USB identity and V4L2 capture capability. A metadata node cannot be selected as a capture device. A udev symlink and service condition replace the hard-coded video0 gate. The service owns capture; the display, Gadget and BLE are not prerequisites.

GNU Make was installed with approval. `/scripts/Makefile` includes `/scripts/adelaine.mk`; `/root/Makefile` links to it when no existing file occupies that path. `make help`, `camera-test`, `camera-logs`, `camera-start`, `camera-stop`, `camera-interval INTERVAL=1`, `screen-on`, `screen-off`, `wifi`, and `ble` are local recovery tools. `camera-test` requires a newly published file and successfully decodes it; it does not merely check for a device node.

Screen-off no longer SIGSTOPs the whole display process and its shell. The viewer sleeps while the panel is off, capture continues, and the viewer can wake on local input. A shell already opened by Ctrl+C can use `make screen-on`. Physical keyboard wake still needs operator confirmation.

The BLE server ignored the offset in ATT long reads, repeatedly returning the whole characteristic value. That prevented long status/image responses from completing. It now returns the requested slice.

### Gadget

The terminal is **xterm + Bash + tmux**. The general terminal input popup is now event-driven Tk, with Enter even when its input is empty, comma and all ASCII punctuation, Tab, Ctrl+C and paste. It does not save entered text to popup history. The launcher and other legacy panels still use Pygame; this is not a whole-interface rewrite.

The terminal's Bash initialization sets a graphical sudo askpass helper. Physical directional/face buttons build the agreed token sequence; Start submits and Select deletes a token. An ordinary keyboard can also enter a password. The helper does not store the password. Launcher reboot/shutdown requests use that helper instead of `sudo -n`. Linux passwords were not changed.

Normal Wi-Fi operations use NetworkManager/polkit directly. The installed policy permits the existing `dylan`/`netdev` operator to manage Wi-Fi connections without granting a root shell. A temporary saved profile was created and deleted successfully as dylan. No real SSID/password was replaced.

The mobile-network menu had assumed a straight apostrophe in the iPhone SSID; the saved profile contains a curly apostrophe. The menu now uses actual saved connection names. The saved iPhone hotspot is listed again. The Wi-Fi keyboard also has a punctuation page.

Adelaine control now uses an explicit LE connection through the already installed BlueZ gatttool. Both handles are discovered for each connection; commands wait for acknowledgment and report errors. Generic Bluetooth pairing is not used for Adelaine's control service. Normal keyboard pairing remains available. The saved Adelaine address avoids a scan for every action; absent that file, Bleak is used for discovery. gatttool is an existing compatibility path here, not a claim that it is the preferred long-term BlueZ API.

Radio commands run outside the UI input loop. The radio entry point consistently uses `/opt/gpi-pad`, avoiding an older home-checkout copy. Leaving the radio UI does not cancel an already issued device command.

### Krotoa

The manual hotspot helper now enables Wi-Fi, waits for wlan0 to become available, activates the AP, checks its address and returns a failure if the requested state was not reached. Testing exposed a wake-up race: `nmcli radio wifi on` returned before iwd made wlan0 available. The readiness wait fixes that observed race.

Manual startup no longer enables the AP at every boot. Failed watcher retries are spaced at 60 seconds. The touch action reports subprocess output, including errors, in the real terminal. Status polling is less frequent. The touch keyboard remains Pygame; it was not replaced in this repair.

A local `/scripts/krotoa.mk` supplies `hotspot-on`, `hotspot-off`, `hotspot-logs`, `status`, `wifi` and `bluetooth`. Invoke with `make -C /scripts ...`. Krotoa was left with hotspot OFF, Wi-Fi radio OFF, boot hotspot disabled, and its LTE interface connected. No battery-life improvement is claimed without measurement.

The existing broad passwordless-sudo policy for Krotoa's user was observed and not expanded or removed by this repair. Gadget's new networking policy is separate and narrowly scoped.

## Verified on devices

- Adelaine detected C270 and captured/decoded fresh image 4893 with the blue adapter. A later 640×480 frame was visually inspected and showed the actual room, not a blank or corrupt image.
- Fresh image 5152 was captured/decoded with the Whisplay panel asleep; display process was sleeping, not stopped.
- Capture service restart produced fresh decoded image 5155.
- Gadget's real X display ran the Tk dialog tests: empty Enter, comma entry, and button-sequence input all passed. These are simulated input events on the actual UI, not a physical button acceptance test.
- Gadget's deployed BLE menu action received the final status acknowledgment as dylan.
- Gadget retrieved image 5154 over SSH (31,723 bytes).
- Gadget also retrieved image 5168 over BLE (31,476 bytes) and decoded it successfully. Its SHA-256 matched the source image on Adelaine (`6f94bb129a0bc1e2306284e35336b595a550a47929a73daf3c12e96886755bcd`). Transfer took roughly five minutes; this is a slow fallback, not a practical monitoring transport.
- Normal-user NetworkManager profile creation/deletion passed; permissions remain correct after launcher reload.
- Krotoa's normal user started AP 10.42.0.1 from radio-off with the patched helper, then stopped it. The terminal display service was restarted to load updated controls.
- Local regression tests cover keyboard characters/Enter, network authorization arguments, actual saved SSID spelling, button tokens, camera-node capabilities, image-counter collision recovery, BLE missing handles/long reads, nonblocking radio commands, Wi-Fi readiness and AP activation failure.

## Deployment and recovery

The narrow installers update only the relevant files and save backups plus installed SHA-256 manifests. Full installers were updated to include the same repair paths; they were not rerun over the entire devices. Canonical source is this workstation checkout. The home checkout on Gadget is not claimed to contain uncommitted repairs; `git pull` cannot obtain them until they are committed and pushed.

Latest repair backups:

- Adelaine camera: `/var/backups/adelaine-recovery-20261214.3xo4gB`.
- Adelaine display: `/var/backups/adelaine-display-recovery.2teYmh`.
- Adelaine BLE: `/var/backups/adelaine-ble-offset.lBUTmh`.
- Gadget: `/var/backups/gadget-field-recovery-20261214.dQwhSS` (earlier backups preserve the pre-repair versions).
- Krotoa: `/var/backups/krotoa-field-recovery-20261214.oSH468` (earlier backup `A07To2` preserves initial files).

All 29 checked repaired files matched their installed versions. See [source-to-device hashes](2026-12-14-field-recovery-hashes.json). Restore only selected files from the appropriate backup, then reload the affected service; do not blindly copy an entire backup over the root filesystem. Preserve newer user edits and Wi-Fi credentials.

## Remaining acceptance checks

1. Physical Gadget buttons: open Terminal, paste then Start/Enter; type a comma; use Tab and Ctrl+C; test `sudo true` with the button dialog. Verify cancellation as well.
2. Join the saved iPhone hotspot and a new SSID from Gadget's own UI away from home, with no SSH rescue session.
3. Cold boot each device independently; reconnect the camera after a missing-camera boot. Service restart and the current hotplug were tested, but not the complete cold-boot matrix.
4. Verify a client obtains DHCP and uses LTE through Krotoa's hotspot, then measure LTE-only and AP-on battery draw. AP activation alone is not an end-to-end internet qualification.
5. Verify physical Grafo input wakes the sleeping viewer and Ctrl+C opens the shell.
6. The complete remote-request → BLE → temporary hotspot → SSH photo → shutdown sequence still needs field acceptance. Local control successes do not establish that whole sequence.

The camera still reads a 30-fps stream and saves at 1 Hz. Changing the save interval does not reduce camera duty cycle. No claim is made that this capture implementation is power-optimal.

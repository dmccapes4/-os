# Gadget and Talent: two minimal systems and dependable device connections

## Scope and decisions

Plan requested 16 December 2026. Preserve and back up existing cards before any
reimage. Do not turn this plan into an unreviewed full reinstall.

* **talent / ἀργύριος** (reader name provisional): Koine reader and a small app list. No terminal app or Adelaine
  Photos app. Preserve GGSD, papyri/Greek source work, Logeion, MorphGNT, narration,
  bookmarks and reading state. Network and peripheral controls remain available.
* **gadget:** the terminal system, on a separate card, with an ordinary
  Linux terminal, scripts and Makefiles. No reader stack, model downloads or
  photo gallery. Measure OS footprint and leave room for development files.
  The former `gadget-term` / `tinker` names are retired. These are product names;
  do not rename deployed hostnames or SSH aliases during backup.
* **Storage:** owner confirmed **gadget: 32 GB; talent: 64 GB; κύριος: 8 GB**.
  Preserve `gadget-current` as a provenance image before reuse; it is a separate
  card from the original κύριος card. Identify physical targets by capacity,
  partition UUIDs and contents, not just `/dev/sdX` names. Confirm κύριος's actual
  boot/storage layout before provisioning its replacement card.
* **START confirms/Enter; SELECT returns/back.** A/B must not impersonate these
  actions. Assign other face buttons only to explicit, consistent contextual
  functions. One shared input map generates both behavior and displayed hints.
  Back must not silently discard unsaved text or terminate running work.

## 1. Inventory and recovery checkpoint

Export installed launch paths, button maps, services, NetworkManager profiles
(with secrets kept outside Git), BlueZ bonds, package versions and app data.
Compare source with installed files. Record current SD image/checksum and a
rollback command. Verify Krotoa credentials on the phone, then provision the
same saved profile on Gadget. Do not invent or rotate the password implicitly.
Give the owner a visible hotspot Settings screen with Show/Change password.
A password change must update authorized clients and verify reconnect.

## 2. Reader UX

Open into the reader/app list with consistent START/SELECT navigation. Build a
small network screen, not an embedded configuration utility: scan actual nearby
SSIDs, show signal/security/connected state, select with START, enter credentials,
connect, show progress and actionable errors. Saved profiles are a separate list.
Offer normal automatic connection to saved available networks, without hardcoded
SSID rankings or a home-network requirement. Use NetworkManager's existing API
and normal desktop authorization. Do not conceal command errors or require a
sudo password for routine network selection.

Use the existing display stack initially; replace a renderer only if it removes
an observed problem. A new UI framework is not the goal. No background redraw
loop is needed when the screen is unchanged.

## 3. Terminal card

Use a standard terminal emulator and shell with persistent scrollback, normal
copy/paste and an event-driven on-screen keyboard. START sends Return directly,
including after paste. SELECT closes the keyboard/menu and returns to the prior
view; it must not inject Escape or Ctrl+C into a foreground program arbitrarily.
Explicit terminal buttons provide Ctrl+C, Tab, Escape, modifiers and all printable
characters. Reserve A/B until an unambiguous function is chosen; do not preserve
legacy face-button shell shortcuts.

Each utility has an inspectable script and a short Make target:

```make
## wifi: Scan visible Wi-Fi networks
wifi:
	./scripts/wifi-scan
```

The navigator reads this documented target/description format, shows the script
path, and offers Run, View source and Help. No automatic Makefile rewriting or
executable discovery from arbitrary files. Commands run in a terminal with
stdout, stderr and exit code visible. Long commands remain cancellable and input
focus is explicitly owned by one view. Tests must exercise real terminal input,
not only inspect constant values.

## 4. Local connections and offline behavior

BLE is the preferred control channel between devices, independent of IP or
internet connectivity. Maintain a separate paired-device inventory and a normal
scan of unknown nearby devices. Keep Grafo HID and Adelaine's GATT control service
connected concurrently where hardware permits; validate this on the actual
controllers rather than assume unlimited concurrent links. Use bounded retries,
visible states and reconnection after radio/device restart. Do not disconnect
unrelated peripherals to perform another operation.

For photos, use SSH for an available high-throughput local path, with a resumable
BLE fallback when SSH fails. BLE transfers need explicit size limits, chunk IDs,
checksums, resume offsets and progress/cancel. Test while Grafo remains usable.
The reader need not contain a gallery: retrieval belongs to explicit utilities
or the laptop console. Laptop controls should eventually support direct GATT so
Gadget is not a mandatory relay. Internet registration must never gate local use.

## 5. Optional fleet status publication

Confirmed hostname: `https://fleet.dylanmccapes.systems/status` (the owner
corrected the spelling). This plan does not deploy the endpoint or send status.
When internet is usable, POST authenticated HTTPS status with a stable device ID,
timestamp, software version, radio power, connection state, reachable local
addresses, offered services, USB links as observed locally, battery and last
errors. Never include passwords, private keys, transcripts or photos. “Everything
about connectability” is operational state, not a secret dump.

Queue only the latest pending status offline. Publish on changes with debouncing
and periodic heartbeats; use capped exponential backoff, timeouts and jitter.
Store last-seen time server-side and label stale records. This registry helps
find devices; private IPs are not remotely reachable merely because they are
listed. No automatic hotspot activation or bulk cellular transfers.

## 6. Acceptance gates before either card is called ready

1. Boot with home router off; reader and terminal remain usable.
2. Scan and join a previously unsaved secured SSID using only D-pad and keyboard.
3. Join saved Krotoa and another saved network without re-entering credentials.
4. START works after typing, paste and copying; SELECT returns consistently.
   Every displayed hint matches the physical action in every view.
5. Grafo stays usable during BLE control and an interrupted/resumed image transfer.
6. SSH failure visibly falls back to BLE; absence of both produces a clear error.
7. Router loss, internet loss and fleet endpoint failure do not stop camera,
   keyboard, reader or terminal. Status resumes without a reconnect storm.
8. Power cycle preserves profiles, bonds, scripts and user data.
9. Verify each selected card fits with usable free space, and record idle power and
   memory use. Verify local rollback from a failed app update.

## Delivery order

First inventory and credentials; then one input map and reader network screen;
then a fresh terminal-card prototype; then BLE reconnect/transfer qualification;
finally optional status publication. Commit source, deployment manifests,
operator instructions and test evidence together. Keep private exports out of Git.

## Backup and platform decision

See [the backup and OS assessment](2026-12-16-gadget-platforms.md). Keep the
existing bootable card intact until a complete recovery backup is verified.
No OS flash, package migration, partition change or hardware purchase is part
of this planning checkpoint.

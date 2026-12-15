# Network recovery — 15 December 2026 (Pacific)

## User requirement

Wi-Fi scan must show nearby networks, including unsaved ones. Saved credentials
are a convenience, not a restriction. BLE discovery and Grafo must work without
Wi-Fi. Krotoa is an optional access point; no custom ranking of home, phone and
Krotoa networks should control the devices.

## Findings

- Gadget's custom Wi-Fi menu mixed discovery with saved-profile management and
  contained a hardcoded network ranking. It was replaced with the already
  installed NetworkManager `nmtui` interface. No package was added.
- Adelaine's old network helper disabled other profiles and assigned fixed
  addresses. Its boot helper selected home explicitly. During the offline test
  it associated to Krotoa while retaining `10.0.0.241`, making ordinary SSH fail.
- Adelaine had only Breakdown saved. Krotoa's existing credentials were copied
  directly over SSH into the Pi's root-only configuration, without printing or
  committing the password. Both profiles are now eligible for normal selection.
- DietPi's gateway-ping watchdog independently called ifdown/ifup during roaming.
  Its log overlapped DHCP transitions and it undid a deliberate Wi-Fi block.
  Disabling that watchdog is part of the migration. Stopping it also killed the
  supplicant it had launched as a child, temporarily removing SSH access. BLE
  remained available. The user restarted Adelaine; the final installer completed
  under systemd and disabled the watchdog.
- Grafo had one boot attempt. A zero bluetoothctl exit code was treated as
  success even when BlueZ reported disconnected. The replacement checks actual
  connection state and retries independently on a systemd timer. The previous
  active/exited service state must be stopped once during migration so the
  new timer can recur.

## Changes

### Gadget

System → Wi-Fi opens native nmtui in xterm with the existing D-pad/input bridge.
Nearby networks and saved profiles are separate screens. Select opens the
keyboard; A/Start selects, B backs out, Y/R advances fields, L goes back a field.
The Wi-Fi keyboard does not write input history. `make -C /scripts wifi` scans;
`wifi-saved` lists profiles; `wifi-edit` opens nmtui. Existing credentials are
preserved and custom priorities reset to the normal value of zero.

Bluetooth scans automatically on menu entry and on Y. L/R toggles the saved
view. Selecting Adelaine checks its GATT service, with no IP requirement. Opening
an LE link retries at most three times for transient connection errors; commands
are never replayed by that retry. Connection success is checked against BlueZ's
actual state, not merely a process exit code.

### Adelaine

Debian wpa-roam owns association; its standard action handler owns DHCP. There
are no fixed client IP assignments or custom SSID preference timers. `make wifi`
shows actual scan results and `wifi-saved` shows remembered profiles. Explicit
selection restores eligibility of other saved profiles on both success and
failure. Temporary scan rejection is retried briefly and then reported.

Bluetooth startup, BLE advertising and the Grafo retry timer do not depend on
network-online or a successful Wi-Fi connection. The camera likewise continues
without either network. Photo visits save the actual previous SSID instead of
assuming every connection is home; if that AP is gone, ordinary roaming resumes.

The native configuration is documented by Debian's
[wpa_action manual](https://manpages.debian.org/trixie/wpasupplicant/wpa_action.8.en.html).
It uses a manual wpa-roam interface and a default DHCP stanza.

### Krotoa

Its hotspot credentials and cellular configuration were preserved. The AP was
already on when the USB connection arrived; testing did not make it a boot
requirement. Temporary recovery addresses/routes were removed after DHCP worked.
The credential-sync source no longer writes a disabled profile or installs a
preferred-hotspot scanner.

## Verified during this session

- Gadget raw scan and native nmtui both displayed unsaved access points.
- A local, persistent nmtui test displayed the Krotoa password-entry dialog.
  Cancellation returned to Breakdown. The empty test-created profile was deleted.
  An earlier SSH-hosted test disconnected its own secret agent; that failure was
  not a DHCP failure and is not counted as a failed native local prompt.
- Gadget's launcher system-menu function executed on the device after deployment.
- Grafo stayed connected during a Wi-Fi-only block; camera and BLE services stayed
  active. Gadget queried Adelaine over BLE while Wi-Fi was blocked.
- After DHCP migration, Adelaine obtained `10.42.0.199` from Krotoa and accepted
  SSH via the USB-connected phone. Both saved networks remained enabled.
- A later Grafo reconnect succeeded, but the watchdog had already unblocked
  Wi-Fi. That particular run does **not** prove reconnect while fully offline.
- Automated checks cover unsaved scans, scan errors, credential requirements,
  re-enabling saved networks after failed selection, and false Bluetooth success.

## Deployment and recovery

Gadget's targeted installer: `gadget/handheld/install-field-recovery.sh`.
Current backup from this session:
`/var/backups/gadget-field-recovery-20261214.oQFtF6` (the script's date prefix is
historical). Launcher/system_ops received a subsequent targeted correction.
No full handheld reinstall or new package was needed.

Adelaine's targeted installer: `fleet/adelaine/install-network-recovery.sh`.
Run it under systemd so it survives a Wi-Fi interruption:

```sh
systemd-run --unit=adelaine-network-install --collect --wait \
  /bin/bash /path/to/fleet/adelaine/install-network-recovery.sh
```

The first conversion from static addressing is separate:
`activate-network-roaming.sh` schedules activation and a three-minute rollback.
Reconnect at the DHCP address and cancel `adelaine-network-rollback.timer` only
after SSH works. The live migration's rollback was canceled after successful SSH.
Backup directories are root-only under `/var/backups/adelaine-network-*` and can
contain credentials. Do not publish them. No credentials belong in Git.

## Remaining verification

The restart and final installation completed. In the final offline check at
22:38 UTC, Grafo was deliberately disconnected after blocking Wi-Fi. After
28 seconds it was connected again while rfkill still showed WLAN soft-blocked.
Camera and BLE services remained active. Wi-Fi was restored automatically;
Adelaine joined Breakdown with DHCP address `10.0.0.240`. Gadget successfully
queried its BLE status and camera status.

Physical D-pad text entry in the native Wi-Fi prompt and extended out-of-home
operation remain user checks.
No claim of full field reliability or battery endurance is made by these short tests.


## Terminal controls and laptop console

Gadget Select sends Ctrl+L in the terminal and opens an event-driven Tk keyboard
at the bottom (640×206 on the 640×480 display). It does not erase scrollback.
Start sends Enter even after copying or pasting. A selects/types, B cancels or
interrupts the shell; Y or a short Flag press opens a grid of Make targets.
Utilities run in a separate xterm, so selecting one cannot type a command into
an open editor. Makefile discovery does not execute recipes or rewrite bindings.
Automatic terminal-start Makefile generation was removed; generated screenshot
commands were removed from the live Makefile with a backup.

Krotoa's keyboard now has a Make button with a paginated target grid. The actual
terminal remains xterm; its touch-key panel still uses Pygame. Gadget's new popup
and utility grid use Tk. The existing launcher remains Pygame.

All devices have general Wi-Fi, Bluetooth, status, USB, logs and storage targets
and `make help`; local device-specific camera and hotspot targets remain visible.
The laptop console lives in `fleet/console/` and binds only localhost. It uses
SSH, with Adelaine BLE fallback via Gadget. If DHCP changes Adelaine's IP, its BLE
status supplies the new address and SSH still checks the saved host key.

Validation: 57 Gadget tests, 12 Adelaine tests, and 20 fleet/recovery tests passed.
The new popup ran on Gadget's X display and accepted both empty Enter and comma
input; button-password entry also passed with synthetic input. These are not a
claim that physical D-pad operation has been observed. Krotoa's restarted terminal
service remained active. The console verified all three devices reachable, ran
Gadget Make help successfully, and rejected action requests without its token.

Lightbringer deployment completed at `/home/dylan/dev/kyrios-os`, with a
localhost user service and Fleet Controls desktop shortcut. Gadget SSH and
Adelaine controls over BLE through Gadget are verified from the laptop. Adelaine SSH authorization is also installed and verified through Gadget.
Krotoa SSH authorization was approved but remains pending USB reachability. Krotoa is no longer connected to the workstation's USB bus.

The workstation retained the earlier device keys; only public key material is
used to authorize the laptop. No private keys were copied between machines.
No new packages or firmware images were installed for these changes.


## Follow-up: overnight capture

The requested 22:00–06:00 Pacific hourly schedule is implemented and committed.
The worker closes FFmpeg after each overnight photo and blocks until the next
hour; a persisted hour slot prevents duplicate captures on restart. At 06:00 the
day interval resumes. Boundary and daylight-saving tests pass (93 tests total
across the three test groups after adding these tests).

Live installation completed, backed up under
`/var/backups/adelaine-night-20261215.A0HZBU`. The C270 was reconnected and an
isolated forced-night test on the Pi captured one photo, exited FFmpeg, and
entered its hourly wait with no capture child left running. A same-hour restart
kept that same single photo; FFmpeg decoded it successfully. The normal service
was restored with the actual 22:00–06:00 Pacific configuration and daytime 1 Hz.
The next real overnight boundary has not yet elapsed.

During deployment the Pi temporarily lacked a DHCP lease; logs showed repeated
association/key-negotiation events and DHCP discovery. After the local interface
restart, DHCP assigned `10.0.0.240`. Direct SSH from the workstation still timed
out, while SSH through Gadget worked. The console now uses that relay as another
verified-host SSH path. No static address or network allowlist was introduced.

Lightbringer's local user-service installer now validates its generated unit
before starting it. Its browser code has no internet/CDN dependency. This
workstation need not remain running; remote controls still require a usable
local SSH path, or Gadget for the implemented Adelaine BLE relay.

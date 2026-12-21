# Gadget: Kali terminal utilities

Raspberry Pi Zero 2 W in a RetroFlag GPi CASE 2W, Kali 2026.3 ARM 32-bit,
640×480 Linux framebuffer console. The menu uses stock `dialog` in a `tmux`
popup; it does not start X, GTK, QTerminal or Onboard.

## Use

Log in with the configured controller sequence and START. The existing user is
`kali`. Normal Linux PAM verifies its password. The local profile then starts
or reattaches tmux. SSH remains independent:

```sh
ssh -i ~/.ssh/id_gadget kali@10.0.0.160
```

The address is DHCP and may change.

| Control | Login | Terminal/menu |
|---|---|---|
| D-pad | Sequence directions | Arrows / select row |
| START | Submit password | Enter / open selection |
| SELECT | Clear unfinished sequence | Escape / cancel menu |
| RetroFlag | Bottom keyboard | Open utility popup over current task |
| X | Bottom keyboard | Bottom keyboard |

Release D-pad to neutral between presses. The bridge rejects incidental diagonal
contacts during the same press. A/B were physically verified as 304/305 on this
controller. Their console mappings type `a`/`b`; menu confirmation uses START.
A/B are not interchangeable confirm/cancel buttons.

`gadget` opens the menu explicitly. `make help` in `/home/kali` lists inspectable
utilities. The popup returns to the prior terminal when closed; it does not kill
that terminal task. Interactive programs such as nano and bluetoothctl keep their
normal exit commands. SELECT cancels dialog screens; it does not universally
terminate arbitrary Linux programs.

Utilities: shell, Wi-Fi scan/connect, Bluetooth scan and bluetoothctl, SSH,
nano notes, htop, system status, routes/connections, ping, boot warnings,
services, storage, package update listing, and confirmed reboot/shutdown.
Errors and command exit status remain visible. Update listing does not install
or upgrade packages.

## Files and deployment

- `gadget-menu`: terminal dialog list, Wi-Fi selection and input forms.
- `gadget-utility`: direct dispatch to inspectable standard Linux commands.
- `gadget-wifi`: existing wpa_supplicant socket interface; credentials arrive on
  stdin, not command arguments. Scan includes unsaved networks. New personal
  WPA/WPA2 profiles persist to /etc and Pi-Tail's boot config. Enterprise, WEP,
  and WPA3-only setup are rejected with errors by this simple form.
- `gadget-pad.c`: blocking event-driven gamepad → Linux virtual keyboard bridge.
- `/usr/local/bin/gadget-pad`: compiled natively during deployment, then run
  directly by systemd. No boot-time compiler is used.
- `gadget-pad.service`: enabled at boot, retries disconnected input devices.
- `gadget-console.sh`: tty1-only authenticated login → tmux.
- `gadget-tmux.conf`: F12/RetroFlag → terminal popup, 10,000-line history.
- `controller-login.conf`: preselects kali but retains password authentication.

For routine development, deploy the explicit source manifest from a workstation:

```sh
make -C gadget/kali deploy DEVICE=kali@10.0.0.160 SSH_KEY="$HOME/.ssh/id_gadget"
```

The key must already be authorized and the host identity verified. The deploy
script copies source, follows the shared BLE-helper symlink, builds natively,
runs the device tests, then installs/restarts the input services. It never
copies a workstation executable onto the ARM device. It preserves passwords,
network profiles and unrelated files. On Gadget, `make update` applies source
already copied into `/home/kali`. `requirements.txt` records native dependencies;
these utilities need no pip packages. Profile changes take effect at the next
local login. Do not reflash the card for application changes.
`apply` always rebuilds the native C programs before testing, so installation
verifies the current source rather than relying on timestamps. The workstation
and Gadget epoch clocks were checked and agree; their displayed timezones differ.

## Validation and remaining work

Previously verified live: display, Wi-Fi/SSH, controller button mappings and
successful sequence login. Local controller and Wi-Fi-helper tests pass.

16 December: the terminal replacement was installed offline onto card BOOT UUID
`3ACD-4EF3`, ROOTFS UUID `6b774760-d8bf-42a2-9619-f2230ee4c7c1`. Installed files
were compared with source. The obsolete graphical session launchers were removed.
Native compilation and terminal menu rendering have now passed on the Pi.
Physical menu controls and the complete login-to-menu flow still need verification. The earlier graphical menu screenshot does not verify this version.

A bottom console keyboard is installed as `gadget-keyboard.service`. It adapts
the GPL fbkeyboard approach to the existing GPi controller and Linux console
font, using fbdev and uinput. X opens it; D-pad selects a key; START types;
SELECT/X closes it. Physical keyboards remain normal Linux keyboards. The
keyboard includes comma, digits, punctuation, Enter, Backspace, Tab and
modifiers. Opening it in the shell sends Ctrl+L and reserves terminal space
above it; opening it at login never inserts Ctrl+L into the password. It waits
for input, without a display clock or graphical server. Its source and license
are installed under `/usr/local/share/gadget/`.

The first panel test failed. Its journal later showed `console size: Input/output
error`: getty/login had hung up the terminal handle retained by the keyboard.
The service now reopens tty1 for each toggle and reports framebuffer damage
through the fbdev write operation. This version was rebuilt, tested and installed
on the Pi; a live toggle reserves 30 rows above the keyboard without an error.
The owner confirmed that the bottom keyboard is visible, the D-pad moves its
highlight, X opens/closes it, and SELECT closes it. START emits normal Linux key
events. Physical power-off remains a separate check.

Linux `LOGIN_KEEP_USERNAME yes` keeps `kali` selected after a mistyped password.
A real pseudo-terminal login test confirmed that PAM rejects the wrong password
and asks for the password again without asking for a username. Authentication
and the configured password remain normal Linux login behavior.

Saved boot logs showed successful Breakdown association and DHCP at
10.0.0.160. They did not establish a cause for the later connection loss.
An earlier image boot had Broadcom firmware crashes; do not assume every later
outage has that cause. The last inspected boot ended with a power-button shutdown.

## Display and USB

The existing GPi KMS configuration remains in `/boot/firmware/config.txt`:
RGB666 padhi, 640×480, 19.2 MHz panel clock, PWM audio GPIO18/19. dwc2 is set
`dr_mode=host` for the case USB gamepad (045e:028e, xpad).
`pi-tailms.service` is disabled because mass-storage gadget mode claims the same
USB controller. Use Wi-Fi SSH while the case gamepad is active.

The case switch is a kernel `gpio-shutdown` input on BCM26. Logind requests
poweroff; `gpio-poweroff,gpiopin=27,active_low=1` releases the case's power hold
after shutdown. `configure-console.sh` installs this configuration without
driving GPIO27 low on a running system. A reboot is required to load the new
overlay. The subsequent physical switch/power-release test is still pending.

Pi-Tail copies `/boot/firmware/wpa_supplicant.conf` and `interfaces` at boot.
Imager's separate `network-config` did not configure this installation's active
supplicant; Breakdown credentials were transferred to its DHCP `home` profile.
No network passwords are included in the repository.

## Recovery and diagnostics

```sh
sudo journalctl -b -u gadget-pad
sudo /usr/local/bin/gadget-pad --login-state
cat /proc/bus/input/devices
```

Before offline replacement, installed launch files were backed up on the card
under `/var/backups/gadget-terminal-20261216/`. Original display/network boot
files are in the workstation's private `device-backups/gadget-kali-display-20261216/`.
A root-only pre-password-change shadow backup exists on the Pi; do not commit it
or restore it over subsequent unrelated account changes.

To stop automatic tmux startup, remove `/etc/profile.d/gadget-console.sh`.
To restore ordinary username/password console login, disable gadget-pad, remove
`/etc/systemd/system/getty@tty1.service.d/controller-login.conf`, run
`systemctl daemon-reload`, and restart getty@tty1 only after saving console work.
SSH key access is independent of these local console controls.

## Adelaine camera over BLE

For small BLE transfers, use `make thumbnail` or the menu's latest-thumbnail
entry. It retrieves a JPEG fitted within 320×240, preserving aspect ratio and
never enlarging a smaller source. `make capture-thumbnail` takes one photo and
retrieves that photo's thumbnail. `make latest` and `make capture` continue to
retrieve full-size photos. Thumbnail files live separately under
`~/adelaine-images/thumbnails/ID.jpg`; originals are not overwritten.

`make photos` lists up to 16 newest nonempty stored IDs. To browse older pages
or fetch a selected preview:

```sh
gadget-adelaine list --before 285
gadget-adelaine thumbnail --id 284
gadget-adelaine latest --id 284
```

Adelaine creates and atomically caches thumbnails with its existing FFmpeg;
no additional Python packages are required. Cached bytes remain stable for
resumed transfers. Metadata and chunks use separate `thumbnail-info` and
`thumbnail-chunk` commands with the same checksum/offset checks as originals.

An optional `--backend bluez` uses `python3-dbus` and public BlueZ GATT methods
on hosts without gatttool. It requires BlueZ's experimental `PreferredBearer`
property to select LE for this dual-mode peer, and closes only a connection it
opened. Gadget keeps gatttool as its default. Kangaroo Pouch's native D-Bus
transport is being qualified; do not infer LTE relay completion from host tests.

`make adelaine`, `make capture` and `make latest` call `gadget-adelaine` directly
over Bluetooth LE. They do not use TCP, Wi-Fi, SSH or a hotspot. The saved address
in `/etc/gadget/adelaine.address` is a discovery hint; re-pairing/replacing the
device requires checking that address. `gatttool` opens an explicit LE link and
negotiates its MTU before discovering the command/status characteristics.

Adelaine needs the camera-only extension in `fleet/adelaine/ble-status/`.
`capture` takes one photo and retrieves its published numbered image. `latest`
retrieves the most recent complete stored JPEG without taking another. Transfers
are pinned to one numeric ID, show the size in bytes and KiB, and verify SHA-256
before atomically replacing the destination in `~/adelaine-images/`.
For example, `480/55965 bytes` means 480 of **55,965 bytes (54.7 KiB)** of one
JPEG, not 55 MB or a collection of photos. Interrupted image reads reconnect at
the same ID and offset, with at most two reconnect attempts per read. A failed
or corrupt transfer leaves an existing file intact.

The transport recognizes Bluetooth characteristic read failures and retains
their actual reason. It retries a failed status read up to three times without
repeating the command write. An uncertain capture result explicitly says that
capture was not repeated; use `make latest` to retrieve a photo that may already
have been taken. Errors and a nonzero exit status remain visible in the utility
terminal.

Live qualification on 21 December: Gadget retrieved all 20,027 bytes of
Adelaine image 284 over BLE and verified SHA-256
`b49b9081e09d75985711ce61d2e7b1fccb764a07e3dbf4bb90b76c04ccc8b1a0`.
The transfer took about 27 seconds and saved `/home/kali/adelaine-images/284.jpg`.
The replacement Adelaine's effective service mode is camera-enabled. A later
test retrieved image 285, **55,965 bytes**, with SHA-256
`c18f5e4296d2cc5327ca5c0cc14936896312fbb51b7113d18635a1c7bd54e2e2`.
The test terminated only its own Bluetooth client at 480 bytes; reconnection
resumed the same image and the complete checksum matched. The verified photo is
stored at `/home/kali/adelaine-images/285.jpg`.

Capture returned `UVC capture device absent` while Generic `349c:3601` “HD video”
exposed only USB mass storage. Selecting PC-camera mode exposed UVC interfaces
and Adelaine produced new photos. One earlier 75,728-byte transfer was
interrupted by Adelaine rebooting at 61,920 bytes; its boot log confirmed the
restart. Do not treat a device reboot as a completed transfer.

A later manual-capture test sent the capture write, deliberately exercised an
invalid status read, then lost the BLE process while Adelaine also stopped
answering SSH. The client reported `capture result unknown` and did not repeat
capture. A successful new capture/download is still unqualified; do not infer it
from the successful stored-image recovery test. Grafo reconnect attempts were
also present, but their involvement in either outage has not been established.

The subsequent unmodified capture command returned a definite camera error over
BLE: FFmpeg received no frame before its 20-second timeout. The server now sends
`err capture camera frame timed out after 20s; no new image confirmed` and logs
the complete local error in `journalctl -u adelaine-ble`. Standalone one-frame
tests also failed at 1280×720 and 640×480; the kernel reported
`dwc2_hc_halt() Channel can't be halted`. This camera/USB fault remains separate
from the verified stored-photo transfer. No camera worker, schedule or network
configuration was replaced by the BLE update.
The separate fleet terminal transport carries SSH **over BLE**, but the camera
commands above do not invoke it.

One earlier Wi-Fi outage was captured as `brcmf_fw_crashed` / a firmware trap,
after which wlan0 disappeared. The Kali image has Nexmon firmware and its DKMS
driver installed. Power cycling restored wlan0 and DHCP. A live Wi-Fi scan then
returned saved and unsaved networks. The firmware-crash cause has not yet been
reproduced or fixed; no new network allowlist, firmware replacement or Wi-Fi
watchdog was installed as part of this repair.

Controller startup regression: boot-time compilation failed under the service's
read-only filesystem restrictions, leaving button login inactive. Removed
boot-time compilation, compiled natively over SSH with an explicit temporary
directory, passed self-tests, and restored direct binary startup. The service
was verified active and recognizing the password prompt. No password change
was needed for this repair.

## Grafo keyboard

`make grafo` reconnects the saved keyboard; `make grafo-status` reports its state.
The terminal menu has matching entries. `gadget-grafo` uses standard bluetoothctl
with bounded timeouts and visible errors; it does not depend on Wi-Fi or re-pair
on each use. Wake the keyboard before connecting.

After initial pairing, run `sudo gadget-grafo save ADDRESS`. This verifies an
existing bond, trusts the device, and stores only its address in
`/etc/gadget/grafo.address`. BlueZ stores bonding keys privately under
`/var/lib/bluetooth`. Pairing and reconnect require live verification; installing
the script alone does not establish a pairing.

Live Grafo qualification: keyboard discovered as E7:2F:28:5F:A2:6D, paired,
bonded and trusted on Gadget. Address saved to /etc/gadget/grafo.address.
Linux registered Grafo keyboard and mouse input devices. The reconnect script
successfully changed Connected:no to Connected:yes. A later check observed a
remote disconnect; wake the keyboard before retrying. Sustained idle/reboot
reconnection has not been qualified, and no periodic reconnection timer was added.

## Grafo keyboard controls and reconnect

Grafo works as a normal Linux HID keyboard. The account on this image is `kali`;
when the console shows only `Password:`, the account is already selected. Typed
password characters remain hidden. Physical Enter, Tab, Backspace, arrows and
Ctrl+C are passed through the kernel rather than intercepted by the controller
bridge.

- Ctrl+G or F12 opens the terminal utility menu. Escape returns.
- Tab and Enter work normally in prompts and utilities; Ctrl+C interrupts a
  terminal command. Nano retains its stock Ctrl+O save / Ctrl+X exit shortcuts.
- Shift+PageUp enters tmux scrollback; arrows/PageUp/PageDown move, q exits.
- Standard tmux prefix Ctrl+B remains available: `[` enters copy mode, `]`
  pastes the tmux buffer. This is local tmux copy/paste, not a desktop clipboard.
- `make grafo` requests an immediate reconnect; `make grafo-status` reports state.

`gadget-grafo.timer` checks every minute, starting shortly after boot. If already
connected, it makes no connection attempt. If Bluetooth is deliberately off, it
leaves it off. Reconnect uses the saved bonded address and never auto-pairs unknown
devices. It has no Wi-Fi or network-online dependency. To stop automatic checks:
`sudo systemctl disable --now gadget-grafo.timer`.

Live reboot test preserved the bond, address and enabled timer. Grafo subsequently
advertised a different static address (C3:87:50:41:A2:6D), which was explicitly
paired, trusted and saved in place of the previous address. Its earlier saved
bond had no IdentityResolvingKey section; the script cannot assume a newly
advertised static address is the same trusted identity. Wake an existing pairing
with a regular key; if its pairing mode changes identity, pair and save it again.
No pairing keys or device address are hardcoded in the reconnect program.

Owner confirmed successful physical Grafo login after charging and pairing its
current identity. This validates password typing, punctuation and Enter; the
separate Tab/arrows/Ctrl+C test remains unperformed.
Software tests cover radio-off policy, already-connected behavior and refusal
to save unpaired devices. The reconnect service completed successfully after
configuration; scanning and pairable mode were turned off afterward.

Latest live confirmation: Grafo was charged and re-paired as C3:63:AB:5F:A2:6D;
BlueZ confirmed paired/trusted/connected and Linux registered its keyboard input.
The address file was updated and the owner confirmed successful Grafo login.

## New Adelaine BLE link (Armbian)

The new Armbian device at 10.0.0.241 provides BLE service
`a1e10001-ade1-4000-8000-00000000ade1`. Gadget's saved target is in
`/etc/gadget/adelaine.address`. Run `make adelaine`,
`sudo /usr/local/bin/gadget-adelaine status`, or select
**Adelaine: connect over BLE / status** in the terminal utility list.

The client opens an explicit LE connection using the already installed stock
BlueZ gatttool, discovers the command/status characteristic handles, writes
`status`, reads the reply, then closes the link. No Bleak dependency, IP routing,
SSH session or Wi-Fi connection to Adelaine is used for that exchange. Status
reports the hostname, latest image ID and camera service mode. The camera
extension supersedes the original status-only installation; see
[Adelaine's BLE setup](../../fleet/adelaine/ble-status/README.md) and the camera
commands above. Network-changing commands are not part of the camera service.

Initial connection allows three attempts with a 10-second connect timeout each;
failed attempts display their reason. These retries happen before sending any
command. Read-only image requests may reconnect as documented above; controller
commands are never automatically replayed. Simultaneous live Grafo keyboard and
camera links still need physical qualification.

# Gadget handheld development

This directory is the source for the Linux launcher, reader, terminal/input
layer, video client, Adelaine viewer and `/scripts` command deck. The normal
workflow is edit → check → deploy the changed file → relaunch its app. A full
OS image is not the unit of development.

## Source versus runtime

| Source | Installed destination on Gadget |
| --- | --- |
| `menu/` | `/opt/gpi-menu/` |
| `menu/apps/` | `/opt/gpi-menu/apps/` launcher manifests |
| `pad/` | `/opt/gpi-pad/` |
| `reader/` | `/opt/gpi-reader/` |
| `video/` | `/opt/gpi-video/` |
| `scripts/` | `/scripts/`; `~/scripts` points there |
| `requirements.txt` | Python dependencies for an isolated development environment |

The device checkout is `~/kyrios-os`. Running `git pull` in `~` is not sufficient;
use `git -C ~/kyrios-os ...`. Pulls bring down committed/pushed changes only.
Local edits in `/scripts` or `/opt` are not automatically captured by Git, so
bring intended fixes back into their matching source files before committing.
Do not overwrite `/scripts/Makefile` merely to change a single helper.

## Targeted update example

On Gadget, after reviewing the source diff, this updates one user-owned shell
helper without reinstalling packages or replacing bindings:

```sh
cd ~/kyrios-os
bash -n gadget/handheld/scripts/adelaine.sh
install -m 755 gadget/handheld/scripts/adelaine.sh /scripts/adelaine.sh
```

Include its companion `.adelaine_lib.sh` when changing that interface. Shell
commands run the new file next time. For root-owned files, inspect the diff and
use a deliberate operator sudo install, then relaunch the affected app. Do not
restart the entire X session while an editor has unsaved work.

For a viewer debug launch, use a terminal inside Gadget's existing X11 session:

```sh
python3 ~/kyrios-os/gadget/handheld/menu/adelaine_photos.py
```

This starts the app's SSH monitor automatically; it is not an offline-only
rendering test. An ordinary remote SSH shell may lack DISPLAY/Xauthority and
input permissions. Do not use `xhost +` or assume that setting DISPLAY alone
provides those permissions. There is no general file-watching live reload.

Current radio scripts prefer the checkout's `pad/radio_deck.py` when available.
Other launch paths still use `/opt`, including the installed Photos manifest.
Check the actual entry point before concluding that a source change is live.

## Dependencies and checks

The device installer uses Debian packages for Python/Tk/Pygame/evdev/Bleak,
FFmpeg, mpv, xterm/Openbox, ddgr/w3m and other runtime tools. `requirements.txt`
contains Python dependencies only; it cannot configure X11, gamepad permissions,
GPIO or boot overlays.

For workstation development, create/use an isolated environment before
installing [requirements.txt](requirements.txt). Do not install into system
Python with pip. Existing on-device packages can be used for targeted checks;
a new environment is not required for every script change.

From the repository root:

```sh
python3 -m unittest discover -s gadget/handheld/tests -p test_adelaine_scripts.py
bash -n gadget/handheld/scripts/adelaine.sh
python3 -m py_compile gadget/handheld/menu/adelaine_photos.py
```

Syntax or script tests do not qualify physical buttons, display output, Wi-Fi
roaming or battery use. The Photos app's exit/input issue remains open; see
[the Adelaine guide](../ADELAINE_CONNECTION_HANDOFF.md).

## Full installation

`install-handheld.sh` installs packages, updates system files, copies applications,
sets input permissions and configures the session. It can replace application
manifests and script bindings. It is appropriate for a fresh device or an
intentional broad reinstall after reviewing local changes.

`upgrade-gadget.sh` transfers the tree with rsync `--delete`, then runs the full
installer remotely. Its name does not mean it is a lightweight Git update.
Neither script should be run as a routine response to every UI error.

Normal shutdown/reboot retains configuration. Reflashing the SD card replaces
it. Boot/hardware instructions live in the [Gadget README](../README.md), while
Adelaine's capture/Whisplay setup belongs in
[its own device guide](../../fleet/adelaine/README.md).

## Field recovery: input, Wi-Fi and BLE

See the [repair record](../../docs/audits/2026-12-14-field-recovery.md) for deployed changes, local Makefile commands, backups, verified tests and remaining field checks.

## Ordinary Wi-Fi and Bluetooth discovery

The launcher **System → Wi-Fi** opens the installed NetworkManager `nmtui`
interface in xterm. **Activate a connection** lists visible access points,
including unsaved ones, and asks for credentials. **Edit a connection** is the
separate saved-profile list. Existing credentials remain intact; custom
Breakdown/iPhone/Krotoa rankings were removed. NetworkManager handles automatic
connection to available saved networks.

D-pad moves, **A/Start** selects, **B** backs out, **Y/R** moves to the next field,
**L** moves to the previous field, and **Select** opens the on-screen keyboard.
The keyboard does not record input history. **Hold Flag** exits the Wi-Fi window.
This is the same installed X11/input stack, with no additional packages.

`make -C /scripts wifi` scans every visible SSID; `wifi-saved` lists saved
profiles and `wifi-edit` opens nmtui. Wi-Fi control uses ordinary NetworkManager
permissions for `dylan`, without a sudo-password prompt.

The Bluetooth menu scans on entry and with **Y**. Unsaved devices are included;
**L/R** switches between discovered and saved devices. Selecting Adelaine checks
its GATT control service, rather than trying to connect it as a keyboard.
Bluetooth control does not require an IP connection to Adelaine or a particular
Wi-Fi network. See the [network repair record](../../docs/audits/2026-12-15-network-recovery.md).


## Terminal keyboard and utilities

Select opens the compact bottom keyboard after sending Ctrl+L to the terminal.
The prompt moves above the keyboard; L/R scrollback remains available. Start
sends Enter directly, including after copying or pasting. The keyboard includes
comma, Tab and symbols. A selects/types; B erases or closes the keyboard and
sends Ctrl+C when used directly in the shell.

Y or a short Flag press opens the Make utility grid. D-pad moves, A/Start runs,
B/Flag closes, L/R changes page. Utilities open in a separate xterm and display
output and exit status. Start closes a completed utility. They are not injected
into an editor in the original terminal. Hold Flag exits the terminal.

`make help` from the home directory lists available commands. `make wifi` scans,
`make wifi-edit` opens native network setup, `make ble-scan` discovers nearby
Bluetooth devices, and `make adelaine-hotspot` requests Adelaine's saved Krotoa
connection over BLE. `make edit-tools` opens `/opt/gpi-pad/xterm_gamepad.py` in
nano for inspection; saving root-owned code requires elevated permission.

The grid reads the actual Makefile, including custom targets. Opening Terminal
does not regenerate the Makefile or turn arbitrary image files into commands.

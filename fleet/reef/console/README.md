# Reef touch terminal and phone commands

Reef is Motorola fogona ZL8326FWKM, running Debian. Normal USB SSH is
`root@172.16.42.1` with the dedicated operator key. This is a different phone
from Krotoa.

## What boots

The physical console automatically logs in as the existing unprivileged
`kangaroo` account and opens **stock XTerm plus Onboard**. Onboard is docked
across the bottom of the 720×1600 screen, 480 pixels high. The terminal occupies
720×1120 above it. Native docking reserves the space; the keyboard does not
cover the shell prompt. Compact layout includes numbers, punctuation, Tab,
Enter, Ctrl, Alt and arrows. Auto-hide is off.

XOrg uses the framebuffer driver and libinput touchscreen support, with GLX
and automatic GPU addition disabled. Matchbox Window Manager handles the two
windows. There is no custom terminal, keyboard renderer or polling loop.
Kangaroo Park's Safari/viewer and idle services remain disabled; their files
are retained. XOrg, XTerm and Onboard all run as `kangaroo`, without a root
X server, passwordless sudo, or root autologin.

Physical access grants this local account without a password, just as the
previous appliance did. SSH authentication is unchanged. SSH sessions remain
ordinary shells; the touch session starts only on physical tty1.

## Phone utilities

From the home directory:

```sh
make help
make status
make phone +15551234567
make calls
make hangup
make sms +15551234567
make inbox
make keyboard
make qwen-chat
make hotspot
make hotspot-status
make hotspot-password
make hotspot-off
```

Replace the example number; do not type braces. SMS asks for a one-line message:
Enter sends, Ctrl+C cancels. Empty messages are rejected. Punctuation is passed
through a private temporary file, removed afterward. ModemManager retains SMS
objects; `make inbox` lists IDs and `mmcli -s ID` reads one.

The Makefile invokes inspectable scripts in `/usr/local/bin`. Carrier errors
remain visible. Calls and SMS require a registered modem. The active local
account uses Debian's standard ModemManager permissions, verified for the local
shell process without sudo. Root SSH has the same Makefile in `/root`.

Reef registers on Verizon LTE and reports non-emergency voice support. Real
call audio and recipient SMS delivery remain unqualified; no call or SMS was
sent while testing the console.

## Local Qwen

`make qwen-chat` opens a native llama.cpp conversation with the existing
Qwen3-0.6B Q4_K_M model. It runs entirely on Reef, without an HTTP server,
workstation, Ollama daemon or network. Type a message and Enter; Ctrl+D exits.
Ctrl+C interrupts generation. The model is small enough for this phone; answers
from a 0.6B model can be inaccurate. Context is 2048 tokens, replies are capped
at 256 tokens, and inference uses four threads only while the command runs.

The engine is `/usr/local/lib/reef/llama-completion`, and the readable model is
`/var/lib/reef-models/Qwen3-0.6B-Q4_K_M.gguf`. Modem runtime data remains private
under `/var/lib/reef`; its permissions were not relaxed to expose the model.
`/etc/reef/qwen-chat.jinja` is the model's own chat template with its native
non-thinking branch enabled. This avoids spending battery producing hidden
reasoning before a short reply.

Build source: llama.cpp commit `39e0748777b8a47d1cf513f5f094fe7fc27f62df`,
GCC 12 cross compiler in `krotoa-builder:v0.0.1`. CMake uses `armv8-a`,
`GGML_NATIVE=OFF`, `GGML_CPU_KLEIDIAI=OFF`, `BUILD_SHARED_LIBS=OFF`,
`LLAMA_CURL=OFF`, `LLAMA_OPENSSL=OFF`, `LLAMA_BUILD_TESTS=OFF`,
`LLAMA_BUILD_EXAMPLES=OFF`, `LLAMA_BUILD_TOOLS=ON`, `LLAMA_BUILD_SERVER=OFF`;
build target `llama-completion`. The older armv8.2+dotprod+fp16 binary is
unsuitable for Reef's CPU. Source/build evidence and engine backup are retained
privately in `device-backups/reef-touch-20261219/`.

Model SHA256: `ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a`.
Engine SHA256: `ac4b6899f57365387ea5661d27598dc27040ba92465bbafe2691043d97284338`.

## On-demand LTE hotspot

`make hotspot` starts NetworkManager's `reef-cellular` data profile, enables
Wi-Fi, then activates `reef-hotspot`. Network **Reef** uses a saved private
password, 2.4 GHz channel 6, and gateway `10.42.1.1/24`. NetworkManager provides
DHCP, DNS and nftables sharing. `make hotspot-password` displays the saved
password from the active local console; `make hotspot-status` reports state.
The hotspot is metered cellular access; large downloads consume the SIM plan.

`make hotspot-off` stops the AP and disables Wi-Fi while preserving LTE data.
AP startup failure also preserves LTE, including a pre-existing remote relay
connection. Neither path disconnects `reef-cellular`. This source correction
was tested on 22 December 2026; it has **not been deployed to the unattended
Kangaroo Pouch in Napa**. Its older installed helper may still disconnect LTE
when stopping the hotspot or cleaning up failed startup.

Initial console provisioning disabled both profiles' autoconnect; the later
Pouch photo-relay installation enabled cellular autoconnect. The helper leaves
those saved preferences unchanged. Wi-Fi is disabled at boot by
`reef-wifi-off.service`; there is no hotspot watchdog or periodic restart.
The startup helper waits at most 15 seconds for the Wi-Fi backend, and reports
activation errors before cleaning up a failed AP attempt. It never suppresses
NetworkManager's error output. A local AP alone does not establish a remote
maintenance connection from the workstation: the deployed Pouch LTE photo
client has no hotspot/log/shell action. Provision an outbound maintenance
channel on the phone before relying on remote AP/SSH recovery.

The profiles live in root-only `/etc/NetworkManager/system-connections/` and
are restricted to the `kangaroo` account. They are deliberately not in Git.
Cellular APN is `TRACFONE.VZWENTP` for this Family Mobile SIM. USB is excluded
from NetworkManager ownership. The temporary workstation USB default route has
metric 900; cellular's metric 50 takes precedence during qualification.

Wi-Fi uses stock wpa_supplicant and ath10k. Its board data was copied from
Reef's own read-only `modem_b` mount (`bdwlan_fogona_epa.bin`, RET hardware),
with generic firmware-5.bin from the retained Debian firmware-atheros package.
No other phone's calibration or identity files were installed.

Qualified: AP activation, SSID seen from the workstation, DHCP server range,
NAT rules and forwarding on wlan0/data interfaces, LTE HTTPS with DNS, and
local-console NetworkManager permission checks. Association/DHCP/internet from
a separate Wi-Fi client still needs a client test. The workstation stayed on
its normal network throughout.

## Startup files and keyboard settings

| Source | Installed path / purpose |
| --- | --- |
| `console.conf` | `/etc/systemd/system/getty@tty1.service.d/console.conf`; local login |
| `reef-console-setup` | `/usr/local/sbin/reef-console-setup`; restore panel brightness |
| `touch-profile.sh` | `/home/kangaroo/.reef-touch-profile`, sourced by `.profile`; physical tty only |
| `touch-xinitrc` | `/home/kangaroo/.xinitrc`; local D-Bus session |
| `reef-touch-session` | `/usr/local/bin/reef-touch-session`; launch stock apps |
| `20-reef-touch.conf` | `/etc/X11/xorg.conf.d/20-reef-touch.conf`; framebuffer X server |
| `onboard-settings.sh` | `/usr/local/bin/reef-onboard-settings`; one-time stock GSettings setup |

Onboard's settings persist in the console user's normal configuration. The
setup script uses native bottom docking, work-area reservation and XTest key
injection. It is applied once, not on every login. To reapply as root:

```sh
runuser -u kangaroo -- env XDG_RUNTIME_DIR=/run/user/1000 \
  dbus-run-session -- /usr/local/bin/reef-onboard-settings
```

Logs: `~/.local/state/reef-touch.log` and
`~/.local/share/xorg/Xorg.0.log`. If X stops, the original console shell remains
available. `startx` starts the configured touch session again. Restoring
`.profile` from `/var/backups/reef-touch-20261219/profile.before` removes automatic
touch startup. No boot image change is needed to change this UI.

The panel is set to 400/1637 brightness and screen blanking is disabled. The
screen therefore stays lit; a replacement low-power sleep policy is separate
work. Wi-Fi remains off via `reef-wifi-off.service`; USB, LTE and Bluetooth are
independent. See [LTE setup](../lte/README.md) for modem startup and recovery.

## Bluetooth keyboard

BlueZ retains Grafo's pairing privately; `/etc/reef/keyboard.address` stores only
its address. `make keyboard` reconnects immediately, and `reef-keyboard.timer`
tries once a minute. It respects a stopped Bluetooth service or powered-off
radio. Wake a saved keyboard with an ordinary key; re-entering pairing mode can
change its address and require pairing again.

Firmware `qca/apbtfw11.tlv` and `qca/apnv11.bin` was copied from Reef's own factory
`bluetooth_b` partition using a read-only inspection mount. No firmware is
committed here. `reef-bluetooth-address` verifies the recorded hardware identity
and assigns the stable software address `02:4B:52:46:00:04` before BlueZ starts;
this is not a claim about the factory address.

The original kernel lacked UHID. The stock driver was compiled against the
matching prepared headers/configuration/toolchain, loaded normally without
force, and enabled by `/etc/modules-load.d/reef-keyboard.conf`. `build_uhid.sh`
reproduces that build. Grafo paired and bonded, but sustained Bluetooth typing
is still unresolved; the touch keyboard provides independent local input.

## Storage lockup repair

Package writes twice deadlocked in the original kernel's UFS clock-scaling path.
The second trace identified a management command waiting on a paused request
queue while holding the lock that the scaling worker needed. This matches
[CVE-2026-99936 and the published fix](patches/README.md). The earlier display
Oops is recorded separately; it was not needed to reproduce the second hang.

A matching kernel with only the upstream locking-order backport was built,
booted first in RAM recovery, then installed as `/boot/vmlinuz.gz` on the Linux
userdata filesystem. Kernel configuration and built-in symbol exports remain
identical; existing modules retain the same release and ABI. `/proc/version`
identifies the build as `kangaroo@reef-ufs-fix`, build #2.

Before installation, conservative journal recovery completed with an undo file;
a subsequent full read-only filesystem check passed. The old kernel is saved
on the workstation and at
`/var/backups/reef-touch-20261219/vmlinuz-before.gz`. Factory bootloader, modem
and calibration partitions were not changed. Do not apply the filesystem undo
file after subsequent writes without assessing compatibility.

Private evidence: `device-backups/reef-touch-20261219/`, including recovery logs,
filesystem checks, undo file, old kernel and build hashes. The rescue uses the
existing board tree/initramfs and pinned SSH identity. Boot recovery is described
in `docs/handoffs/2026-12-18-reef-ram-rescue.md`.

## Qualification on 2026-12-19

- Fixed kernel booted in RAM and normal Linux; configuration and export comparison passed.
- Interrupted packages repaired, both GUI package installations completed, and `dpkg --audit` is clean.
- Live X window geometry verifies keyboard `720×480+0+1120`, terminal `720×1120+0+0`, work area `720×1120`.
- A fresh settings session reads bottom docking, 480-pixel height and work-area reservation from disk.
- Touch typing appeared in the terminal, and the owner confirmed seeing the UI.
- LTE remains registered; no new blocked-task or kernel Oops appeared during these installations and UI checks.
- Real call/SMS delivery and sustained Bluetooth keyboard input are not qualified by these checks.

Phone-script tests (mocked ModemManager; no recipients contacted):

```sh
python3 -m unittest discover -s fleet/reef/console -p 'test_*.py' -v
```

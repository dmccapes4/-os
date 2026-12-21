# Minnakht: native Linux peripheral hub

Minnakht is the ONN 7 Core tablet (36020962, MediaTek MT8786/MT6768, ARM64,
4 GB RAM). Arch Linux ARM runs directly from its 128 GB SD card. Android's
system and data volumes have been replaced by ext4 storage. The stock
bootloader, calibration, vendor firmware and matching drivers are preserved.
See [the bootstrap and recovery instructions](../onn7core/README.md).

The desktop uses stock **Xorg, Openbox, xterm and tmux**. PCManFM manages files,
Onboard provides a normal virtual keyboard, Blueman manages peripherals, and
Badwolf uses WebKitGTK 4.1. No Pygame terminal, custom text renderer, desktop
polling loop, network allowlist or camera dependency is involved.

The intended orientation is **1024×600 landscape**, with the volume and power
buttons on top. The fleet page uses two columns and terminals maximize into
the available space. Direct XRandR rotation was rejected by the retained
MediaTek display driver; rotation still needs qualification. Onboard remains
an optional stock keyboard; Grafo supplies the normal keyboard and pointer.

## Utilities and files

`make help` lists commands and the scripts behind them. The Openbox menu
(right click, or its normal keyboard menu binding) opens the same stock tools.
The fleet page is local at `http://127.0.0.1:8769/`, works without internet,
needs no JavaScript, and only scans when requested. Connection errors stay in
the terminal that opened the connection. The page binds only loopback and
checks Host and a per-process form token before starting anything.

```sh
cd /opt/minnakht
make help
make status
make scan
make terminal DEVICE=gadget
make network DEVICE=adelaine
make bluetooth
make keyboard
```

`fleet.py` reads `devices.json`; an owner copy at
`~/.config/fleet/devices.json` overrides it. The directory describes intended
peers, not a claim that every device is online or already provisioned. Krotoa
and Kangaroo Pouch are separate phones. Bare-metal Kyrios and Pico/Herrij need
their own adapters; a Linux SSH provider cannot be installed on them.

Media/document commands are ordinary tools: `magick`, `jpegoptim`, `optipng`,
`ffmpeg`, `ffprobe`, `mpv`, `pdftotext`, `pdftoppm`, `pdfinfo`, `zathura`,
`cmark`, `glow`, `mousepad`, `rg`, `fd`, `fzf`, `jq`, `rsync` and `7z`.
`packages.txt` is the inspectable package manifest. The SD remains `/`;
`/srv/storage` and `/srv/extra` use the former internal Android data volumes.
`/srv/storage/dylan` and `/srv/extra/dylan` are writable by the desktop user.

## Fleet transport and Grafo

[The shared BLE provider](../ble-terminal/README.md) carries normal SSH bytes.
The tablet initiates connections, verifies the peer's pinned SSH host key,
authenticates with its own private key, then attaches the peer's tmux session.
Gadget's existing physical-console session is `gadget`. Multiple SSH channels
share one BLE link through OpenSSH ControlMaster. Each peer gets its own link;
the keyboard does not need to disconnect for terminal access.

The tablet's fleet private key stays at `/home/dylan/.ssh/id_ed25519`; copy
only its `.pub` file to peers. Host keys use aliases `fleet-gadget`,
`fleet-adelaine`, etc. Copy those keys through an authenticated connection or
verify a local fingerprint first. Names, IPs and BLE addresses are discovery
hints, never authentication. Wi-Fi is not required for BLE or Grafo.

Grafo was paired and trusted through normal BlueZ. Both its keyboard and mouse
interfaces appeared in Linux and X11. Its bond lives under `/var/lib/bluetooth`,
not in Git. Use Blueman to pair a replacement, or `bluetoothctl devices Paired`
then `bluetoothctl connect ADDRESS` to reconnect an existing bond. Do not put it
into pairing mode on every boot; that can change its address and bond.

## Hardware bring-up

The tablet's vendor kernel has no devtmpfs. `minnakht-devices.service` runs
BusyBox mdev for device nodes; udev still supplies seats, tags and stable paths.
`71-minnakht-seat.rules` assigns DRM and input devices to `seat-minnakht`.
Stock Xorg runs on that separate seat without needing a kernel virtual console.
It listens only locally and uses an Xauthority cookie. MIT-SHM is disabled
because the retained kernel lacks System V shared memory.

`radio-modules.sh` follows the preserved module filename dependency graph.
`radio-init.c` implements the installed WMT driver's hardware-init ioctl and
checks chip ID 0x6768 before proceeding. The open-source connsys daemon handles
firmware requests; `stp-hci-bridge.c` exposes its H4 channel to stock `hci_uart`.
BlueZ owns normal Bluetooth operation, pairing and encryption.

Two demonstrated firmware compatibility corrections are deliberately narrow:

* Clear the falsely advertised optional Synchronization Train clock feature;
  the controller rejects its read command, aborting Linux initialization.
* Keep the requested LE event mask and enable Remote Used Features completion.
  The controller accepts that command but omits it from Supported Commands;
  without its completion event, Linux stalls before ATT service discovery.

No pairing/encryption capability bits or authentication algorithms change.
`test-h4.c` checks framing and the exact changed bytes. The radio runs without
NetworkManager, a Wi-Fi association or a hotspot. Turning Bluetooth off stays
an explicit BlueZ operation, without a watchdog trying to turn it back on.

The connsys daemon comes from the MIT-licensed
[openmttools](https://gitlab.com/Dahrkael/openmttools) work and its
[MT6768 port](https://github.com/Sabslgs/galaxy-a31-postmarketos).
Keep that source and license with the compiled binary; its MT6768 patch prefix
is `soc1_0_patch_mcu`, matching the retained firmware. The exact private build
inputs and logs are in the workstation's device-backups directory.

## Updates and recovery

Run `startup.sh` as root from this source directory to install configuration.
It leaves boot-service selection unchanged. It does not reflash, erase storage
or install packages. `startup.sh --enable` explicitly opts into desktop/radio
startup after those components have been qualified on the device.
`startup.sh --packages` explicitly performs a full signed Arch upgrade using
`packages.txt`. Avoid partial Arch upgrades. The venv uses distribution Python
bindings; `requirements.txt` records them without replacing native GLib/D-Bus
packages through pip.

The required compiled bring-up programs must already be in
`/usr/local/libexec/minnakht`: BusyBox, radio-init, mtdaemon, stp-hci-bridge.
Compile our C tools with a standard static ARM64 toolchain. The root startup
checks for them; it does not download opaque executables.

Badwolf 1.4.0 was built natively from the signed upstream source, SHA-256
`9542978a77fef179e386d803cc3dad340202c354c09201d4200c93b0c95b59d3`.
Its executable is installed, but the stock kernel lacks user namespaces needed
by WebKit's sandbox. Browser launch was tested and failed at that check. Do not
disable the browser sandbox to hide it. A minimal compatible kernel candidate
is being qualified: USER_NS, POSIX_MQUEUE/IPC_NS and DEVTMPFS, while retaining
module version checks, CFI and the vendor drivers. Broad SYSVIPC/VT changes were
rejected because they changed driver ABI checksums.

Current hardware evidence: X11 displays the stock terminal; Bluetooth scans;
Grafo is bonded and exposes keyboard/mouse input; a real Minnakht → Gadget SSH
login over BLE passed, followed by an 8192-byte stdin integrity check and two
concurrent SSH channels on one BLE stream. The initial scan/handshake is slow;
saved scan observations avoid a full scan delay on later connections.
Cold boot, keyboard typing, secure browser rendering, touch, Wi-Fi, audio,
suspend and battery use still require their own qualification. The kernel
battery capacity reading is invalid; do not use it as a battery gauge.

Recovery qualification on 21 December: the original startup image was restored
and read back with its original SHA-256; normal Arch USB SSH returned. Desktop
units remain disabled at boot so the basic recovery path stays available.
Starting X11 again produced display-underflow errors, and the
tablet restarted during further qualification. SD-controller logs include CRC
messages during tuning, while its normal command/data error counters are zero;
those tuning messages do not establish a storage fault. A temporary lower clock
test did not persist because the driver restored its operating frequency. The
cause of the display-underflow failure is not established.
The saved `console-ramoops` crash log then identified the radio failure:
`request_firmware` could not find `WMT_SOC.cfg` through the retained Android
`/vendor/firmware` path; failed WMT initialization led to a vendor power-domain
cleanup BUG. `radio-modules.sh` now checks the preserved config and sets the
kernel firmware search path to `/usr/lib/firmware/onn7core` before loading or
initializing the radio. A fresh live initialization passed, connsys supplied
the preserved firmware, and BlueZ exposed a powered hci0 with central/peripheral
roles. The first reboot also exposed an asynchronous calibration race: the
transport could open before the firmware daemon finished. Its service now
requests BlueZ in the same dependency transaction and permits three startup
attempts within 30 seconds, two seconds apart, for transient open failures.
The subsequent reboot passed with USB SSH, initialized WMT, running firmware
daemon, powered BlueZ and zero failed services. Device nodes and radio services
are now enabled at boot; the desktop remains disabled. A full power-cycle and
actual keyboard typing still require their own tests.

The internal boot image is for startup/recovery. Routine app changes are SD
files, packages, `requirements.txt` and this `startup.sh`; they need no new
whole-card image. Keep one verified original hardware archive and one current
startup image, plus source and small verification logs.

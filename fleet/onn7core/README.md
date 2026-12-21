# ONN 7 Core: Arch Linux ARM from microSD

ONN model **36020962**, codename `onn7core`, board `mid7030_mx_64`, MediaTek
MT8786 / MT6768 platform, ARM64, 4 GB RAM. Native Arch has booted on hardware
with **systemd as PID 1 and the SD mounted as `/`**. USB SSH and SD read/write
work. The native DRM status screen starts on boot at 600×1024, and the owner
confirmed the Arch screen is visible. Touch, radios and suspend still need qualification.

## Boot architecture

The boot partition changed is **`init_boot_a`**. The original kernel (`boot_a`),
vendor ramdisk/device tree (`vendor_boot_a`) and DTBO remain. Android's `super`
and `userdata` volumes have now been discarded and formatted as Linux ext4
storage. The original bootloader still displays its ONN splash and unlocked
orange warning before Linux takes over the display.

The [Android 13+ boot layout](https://source.android.com/docs/core/architecture/partitions/generic-boot)
lets us replace the generic ramdisk while retaining the installed kernel and
its matching vendor drivers. The bootstrap uses legacy LZ4, matching the
[vendor ramdisk format](https://source.android.com/docs/core/architecture/partitions/vendor-boot-partitions).
Never flash the generic kernel shipped in the Arch root filesystem.

1. `init` mounts kernel filesystems and creates device nodes with BusyBox mdev.
2. `load-module.sh` follows the stock `modules.dep` filename graph. Raw
   `modules.load` order failed MMC discovery; ELF dependency names also differ
   from some shipped filenames. Loading the declared file dependencies fixed it.
3. The original MediaTek driver exposes USB NCM, DHCP and key-only Dropbear SSH.
4. The SD is found by UUID `c6afddb7-e46b-469f-8010-e00db8aa4c8e`, mounted at
   `/arch`, and its `/etc/onn-bootstrap.conf` is sourced.
5. `BOOT_MODE=arch` moves kernel mounts into the SD root and executes Arch's
   systemd. Standard OpenSSH and systemd-networkd take over USB maintenance.
   `BOOT_MODE=rescue` keeps BusyBox as PID 1.

Current installed 8 MiB header-v4 startup image SHA-256:
`46487afd4c14e75a703bc809277c6d9e05c5876568fd7ddd9bd4a16fe9d873b4`.
It contains no kernel. Routine packages/apps live on the SD and need ordinary
file updates, without rebuilding this internal image.

## Connect and maintain

USB provides **172.16.44.1** on the tablet and **172.16.44.2** on the workstation,
without advertising a default route or DNS. Gadget MAC: `02:4f:4e:4e:00:01`;
workstation peer MAC: `02:4f:4e:4e:00:02`.

```sh
ssh -i ~/.ssh/id_gadget root@172.16.44.1
findmnt /
systemctl --failed
```

Arch's persistent Ed25519 host fingerprint, retrieved through authenticated
rescue access before boot, is
`SHA256:qDjWRSEbFnKFgiYEkbnY3m5NcJSgZuu/vrT2I6rYiFI`.
Password/interactive SSH authentication are disabled; the provisioned public
key is required. Generic Arch local account passwords are not personalized;
set local credentials before providing a local login interface.

Use `systemctl poweroff` before moving the root card into a workstation reader.
Its `/etc`, `/usr`, `/root` and application files are ordinary Linux files.
Preserve ownership/permissions. Never remove the running root card.

## Native screen and retired Android storage

`onn-linux-screen.service` runs `start-screen.sh`, which decompresses a stock
Arch console font and starts `drm-screen`. It draws the Arch heading, SD root
description and USB SSH address through standard DRM ioctls. It draws once,
then waits without a render loop. This is a status screen; it does not provide
a local shell or desktop yet. `drm-screen --list` inspects display resources
without changing the screen.

`startup.sh COMPILED_ARM64_DRM_SCREEN` installs/enables that service on Arch.
The static diagnostic is built in the existing toolchain container:

```sh
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror \
  -I/usr/include/libdrm drm-screen.c -o /output/drm-screen
```

Once the tools and Make are available on the tablet, `make screen`,
`make screen-stop` and `make screen-status` control it. Output/errors remain
visible in the systemd journal. It has passed an actual reboot test: the
service is active and the connected DSI display has an active 600×1024 CRTC.

After preserving firmware and all three DLKM sets, `retire-android.sh --erase`
discarded only these two partitions, keeping their original GPT entries:

| Former Android partition | Linux mount | Filesystem UUID |
| --- | --- | --- |
| `super`, `/dev/mmcblk0p47` (9 GiB) | `/srv/extra` | `6d6dae07-a05a-44b6-b2e3-1b48d733e9f7` |
| `userdata`, `/dev/mmcblk0p48` (48 GiB) | `/srv/storage` | `e7e1532a-b41c-47ea-82b5-dada95cc72a6` |

Both mount automatically by UUID; SD remains `/`. Android system/apps and data
are erased. Bootloader, calibration, kernel and boot hardware partitions were
kept. The tablet subsequently rebooted into Arch with both mounts, SSH and the
screen service active, and no failed systemd services.

The vendor kernel's initial device events did not populate systemd's device
units, although udev identified the disks. `50-onn-block-discovery.conf` settles
the initial udev queue and reloads the manager once to enumerate that database.
This keeps standard fstab UUID mounts, without a polling daemon. The drop-in
is installed by `startup.sh`.

The retirement script defaults to `--inspect`. Its destructive option checks
the Arch SD root, exact partition names/sizes, mount state, dependent mappings,
preserved hardware marker and original Android super geometry. It refuses to
erase already-converted Linux storage. It is never invoked by `startup.sh`.

Firmware is saved at `/usr/lib/firmware/onn7core`; preserved DLKM files/config
are at `/usr/local/share/onn-hardware`. The off-device archive also retains
vendor libraries/config and original logo assets for future driver work.

## Prepare or recover the card

The repository's `onn-bootstrap.conf` defaults to **rescue**. The installed
card selects **arch**. Editing that root-owned shell configuration from a card
reader selects the next boot without reflashing. Inspect it as executable code.

From native rescue, after verifying `/arch`:

```sh
sh /arch/usr/local/lib/onn-bootstrap/prepare-arch.sh /arch
```

This prepares key-only OpenSSH, systemd-networkd, the matching early modules,
and a 30-second runtime watchdog. It validates SSH settings and leaves the
boot mode unchanged. Stock module metadata omits `modules.order` and built-in
module lists; depmod warns, while early loading uses the original filename graph.

It also installs a temporary three-minute qualification restart timer. After
checking Arch SSH, systemd PID 1 and the SD root, disable it:

```sh
systemctl disable --now onn-firstboot-recovery.timer
```

That timer is **disabled on the installed card**. Rescue has a separate
three-minute restart timer, suppressed by `touch /run/onn-keep-running` or the
SD rescue configuration. The target treats the helper's bootloader restart
request as an ordinary restart; the timer alone does not enter Fastboot.
Without an SD, the internal startup still provides USB rescue. Rescue host keys
are temporary and change after reboot; verify the device before replacing trust.

## Enter Fastboot through USB

The normal preloader serial request has **worked on this tablet**, avoiding
unreliable volume-button combinations:

```sh
make request-fastboot USB_PORT=1-2.1.2
```

Start this on the workstation before restarting the tablet. Adjust the physical
USB port if the cable moves. It matches preloader VID `0e8d`, PID `2000`, receives
`READY`, sends `FASTBOOT` and expects `TOOBTSAF`. It tolerates the short udev
permission transition and needs tty access, normally through `dialout`.
It stops on authentication requirements and sends no download payload.

## Build and verification

`build-bootstrap.sh` takes static ARM64 BusyBox and Dropbear multi binaries,
an Ed25519 public key, and a fresh output directory. Use the existing
`kangaroo-linux-recovery-toolchain:20261206` container for its cross compiler,
cpio, LZ4 and mkbootimg. The builder never flashes or changes boot slots.
`verify-bootstrap.py` checks the actual packed header, compression, ARM64
executables, root ownership and embedded public key.

BusyBox 1.37.0 is statically cross-built for ARM64 with its applet installer
included. Dropbear 2025.89 is statically cross-built without password/PAM
authentication. Keep upstream sources/licenses and build outputs outside Git.
Host Python uses only the standard library (`requirements.txt`) and `.venv`.

```sh
make help
make check protocol-check
make ssh-check DROPBEAR=/absolute/path/to/dropbearmulti
```

The SSH test exercises the actual ARM64 binary under QEMU: public-key login,
remote commands and the startup script's listener options. The protocol test
uses pseudoterminals, including authentication-stop and permission-race cases.

## Evidence and limits

The signed official ARM64 Arch root archive was extracted onto an existing
empty ext4 card without reformatting. Archive SHA-256:
`42a4eeaa038994ffd31fa173256ef2f0ef511358eeb41b9ea1f8626391b9b319`.
About 107 GiB remains free. Hardware checks confirmed `/dev/mmcblk1p1` as `/`,
systemd PID 1, working OpenSSH/networkd, no failed systemd units and a 4 MiB
write/direct-read checksum test.

`backup-hardware.sh` exported one compressed bundle, privately retained at
`~/dev/device-backups/onn7core-20261220/stock-hardware.tar.gz`. All embedded
hashes were checked after transfer. It contains original `boot_a`,
`vendor_boot_a`, `dtbo_a`, `vbmeta_a`, inactive `init_boot_b`, logo assets,
vendor firmware/libraries/config and all DLKM sets. The expanded archive is
about 225 MiB and its 2,097 preserved file hashes were verified. Archive SHA-256:
`5527045c4e6517dcd9d7ec56138641fcf04b403f24e7866ee02ed79e7d0a4f5e`.
**Original `init_boot_a` was replaced before export. Slot B failed an earlier
boot test. Android system/data have since been erased. This is not a complete
Android rollback image.**

A DRM status screen now starts, but an interactive local UI is unqualified.
The stock kernel has no VT console or devtmpfs. Dynamically-created mapper
devices therefore needed explicit device nodes during the read-only backup.
Its journal contains vendor display/BPF/ACL warnings
and an SD tuning warning; the SD read/write test passed. Sustained storage,
battery reporting, charging, suspend, radios, display and touch need separate
tests. A clean systemd service list does not establish full hardware support.

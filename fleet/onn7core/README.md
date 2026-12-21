# ONN 7 Core: Arch Linux ARM from microSD

ONN model **36020962**, codename `onn7core`, board `mid7030_mx_64`, MediaTek
MT8786 / MT6768 platform, ARM64, 4 GB RAM. Native Arch has booted on hardware
with **systemd as PID 1 and the SD mounted as `/`**. USB SSH and SD read/write
work. Display, touch, radios and suspend still need qualification.

## Boot architecture

Only **`init_boot_a`** was replaced. The original kernel (`boot_a`), vendor
ramdisk/device tree (`vendor_boot_a`), DTBO, Android system and Android data
remain. Android does not start through the replaced startup image. The unlocked
bootloader still displays its orange warning.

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
`vendor_boot_a`, `dtbo_a`, `vbmeta_a` and inactive `init_boot_b`.
**Original `init_boot_a` was replaced before export. Slot B failed an earlier
boot test. This is not a complete Android rollback image.** Keep the remaining
vendor/system partitions until needed drivers/firmware have been preserved.

A DRM card node exists, but a local UI is unqualified. The stock kernel has no
VT console or devtmpfs. Its journal contains vendor display/BPF/ACL warnings
and an SD tuning warning; the SD read/write test passed. Sustained storage,
battery reporting, charging, suspend, radios, display and touch need separate
tests. A clean systemd service list does not establish full hardware support.

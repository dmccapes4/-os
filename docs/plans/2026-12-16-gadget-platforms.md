# Gadget / Talent: backup checkpoint and platform choice

16 December 2026, America/Los_Angeles. Recommendations, not authorization to flash.

## Names and intent

* **gadget** is the terminal, scripts, Makefiles and development system.
* **talent / ἀργύριος** is the reader and small app launcher; final reader name is
  still open. Keep Koine texts, annotations, bookmarks and narration accessible
  offline. It must not require the terminal system to work.
* **κύριος** is a separate NVMe-based project. The owner confirmed the 8 GB SD
  goes to it. That card is a boot
  device only if inspection confirms that its root and application data live on
  NVMe. No changes to that machine were made in this checkpoint.
  Subsequent inspection found the repository describes bare-metal boot and
  RAM-backed graph storage, not a demonstrated NVMe Linux root filesystem;
  see [the κύριος inspection](2026-12-16-kyrios-inspection.md) before migrating.

This updates the naming in [the implementation plan](2026-12-16-gadget-split.md).
Existing deployed hostnames and Git directories have not been renamed.

Confirmed card allocation: **gadget 32 GB, talent 64 GB, κύριος 8 GB**. The owner
inserted `gadget-current` into the reader's second slot. Preserve it as an
offline provenance image first: the earlier live backup omitted protected
network credentials and Bluetooth pairing state. Its presence in another slot
does not make it part of the authorized κύριος wipe. Keep the reader's text and
reference corpus local; budget larger space for audio, scanned pages and other
media from actual library sizes rather than promising a content count.

## Observed running Gadget

| Item | Observation |
| --- | --- |
| Board / enclosure | Raspberry Pi Zero 2 W / GPi CASE 2W |
| Userspace | Debian 12 Bookworm |
| Kernel | `6.12.119+rpt-rpi-v8`, aarch64 |
| Card | `mmcblk0`, 29.5 GiB (nominal 32 GB) |
| Boot | 512 MiB FAT, mounted `/boot/firmware`, about 67 MiB used |
| Root | ext4, about 3.3 GiB used / 24 GiB available |
| Device checkout | `12c370bdbb38d234fffdb17dd8ab2cf7841ffa82`, with local changes |
| Workstation checkout at backup | `e4905a57e30034cd44d8fa8cc99b066bef89e53a`, with local changes |

The two checkouts differ. Pulling or reinstalling before preserving the device
would risk losing changes that are not in the workstation checkout.

## Private backup checkpoint

Location: `/home/dylanmccapes/dev/device-backups/gadget-20261216/`.
Its parent directory excludes contents from Git and restricts access to the owner.

* `kyrios-os.bundle`: workstation Git history and refs.
* `uncommitted.patch`, `untracked-source.tar.gz`: workstation source changes at
  the beginning of this checkpoint, before these planning-document revisions.
* `gadget-files.tar.gz`: readable `/home/dylan`, `/scripts`, `/opt`, `/usr/local`,
  `/etc` and `/boot`, including the device checkout and its uncommitted files.
* `gadget-inventory.txt`: installed packages, services, storage layout, saved
  connection names and checkout state. No connection passwords were requested.
* Archive diagnostics and verification results are saved alongside the backup.
* `gadget-git-final.tar.gz`: a second Git-metadata copy taken without parallel
  Git commands, superseding a changed-directory warning in the first archive.

Verification completed: gzip integrity, 3334-member archive listing, matching
live/archive SHA256 for the terminal input script, `/scripts/Makefile` and boot
configuration, complete workstation bundle verification, and extracted device
Git object verification. `SHA256SUMS` records the private backup files.

**This is a live file backup, not a bootable SD image.** Noninteractive sudo is
unavailable. Protected files such as NetworkManager secrets and SSH host private
keys may be omitted; the exact permission failures are in `gadget-files.stderr`.
`/var/lib/bluetooth`, `/root`, the partition table and a full root filesystem are
not included. Do not erase or repurpose the current card based on this backup.

Before reimaging: shut down Gadget, attach its SD to a workstation card reader,
identify it by size/model/serial, unmount its partitions, then make a complete
read-only image to a private backup location. Verify checksum and partition
contents, then test restoration on a spare card. Do not guess a `/dev/sdX` path.
A byte-for-byte 32 GB image cannot be written directly to an 8 GB card. A smaller
installation requires a separate filesystem migration and boot test.

## OS recommendations

| System | Recommended starting point | Reason / decision still needed |
| --- | --- | --- |
| talent / ἀργύριος | Preserve the existing Bookworm Pi OS installation as the compatibility baseline; prototype a minimal reader image separately | Existing panel, audio and input integration can be compared directly; remove terminal coupling in source before changing the OS underneath it |
| gadget on Zero 2 W | Raspberry Pi OS Lite for general shell development; Kali's Zero 2 W CLI image is a valid separate-card trial if its security toolset is wanted | Both still need GPi display/input/shutdown integration. Changing distro does not fix START/SELECT, password entry or Wi-Fi UX by itself |
| gadget on Orange Pi Zero 2W | Trial the board-specific Armbian Debian Minimal image on a spare card | Community-supported: qualify display, controls, radios and power before adopting it; no generic ARM image or Raspberry Pi image |
| κύριος | Keep its existing NVMe OS; prepare an 8 GB boot card only after inspecting the boot chain | Avoid an unrelated OS migration while recovering the handhelds |

Raspberry Pi currently lists **Trixie** as its current OS and provides Lite
without a desktop. Bookworm here is the existing compatibility baseline, not a
claim that it is the latest release. A fresh current image should first pass
panel, audio, buttons, Wi-Fi, Bluetooth and safe-shutdown checks on a spare card.
[Raspberry Pi OS downloads](https://www.raspberrypi.com/software/operating-systems/).

Kali's Zero 2 W documentation says its image defaults to CLI because of the
board's 512 MB RAM, includes its default tool metapackage, and requests a card
of at least 16 GB. Its example image is `armhf`; the current Gadget is aarch64,
so restore source and data, not copied architecture-specific executables.
A 32 GB card is the more sensible Kali trial target than 8 GB.
[Kali Zero 2 W documentation](https://www.kali.org/docs/arm/raspberry-pi-zero-2-w/).

The supplied board photo and product listing identify an **Orange Pi Zero 2W
V1.1, Allwinner H618, 4 GB LPDDR4**. Confirm the detected capacity after boot;
the purchase listing establishes the selected variant, not a live memory test.
The published family options are 1 / 1.5 / 2 / 4 GB. The selected 4 GB model
has eight times the RAM of the current 512 MB Pi Zero 2 W. More RAM alone
does not establish CPU speed, radio reliability or handheld compatibility.
[Manufacturer specification sheet, mirrored PDF](https://cdn.promelec.ru/upload/items/2026/11/10/ORANGE%20PI%20Zero%202W_.pdf).

Armbian lists a Debian 13 Minimal CLI image for this exact model, under
**Community** support and rolling images. This is a bench-test candidate,
not a claim of production qualification for the GPi case.
[Armbian Orange Pi Zero2W](https://armbian.com/boards/orangepizero2w).

## Hardware and battery decision

The GPi CASE 2W is designed for Pi Zero-family boards and includes a 2800 mAh
battery. Treat an Orange Pi conversion as a new hardware integration, not a
drop-in RAM upgrade. [Retroflag specifications](https://retroflag.com/gpi_case_2w.html).

Test the Orange Pi on its proper external power supply before adapting the case.
Verify Wi-Fi/BLE hardware, concurrent keyboard/control connections, display,
input, audio, storage and suspend behavior. Measure idle, active and peak power
before choosing a battery. Capacity alone does not establish voltage, regulator
current capability, charging safety or thermal suitability. Use watt-hours and
measured watts for runtime estimates, accounting for conversion losses.

Two useful experiments remain open:

1. Keep the reader on the small Pi and use the Orange Pi as a separately powered
   development/model host. The reader and local terminal must remain useful
   when that host is absent.
2. Build a larger standalone gadget around the Orange Pi if measured performance
   justifies a new enclosure, display/input integration and power system.

Additional RAM creates room for larger workloads, but it does not establish transcription
or model response speed. Benchmark the actual RAM and CPU
with representative Ramble recordings before promising local latency.

## Next decision checkpoint

1. Complete the protected/offline backup; retain the original bootable card.
2. Confirm Orange Pi RAM and which physical cards are available for each role;
   the 8 GB card is reserved for κύριος.
3. Choose the first terminal prototype OS; use a spare card and retain rollback.
4. Require START = Enter, SELECT = back, visible command errors, unsaved-network
   joining and concurrent BLE keyboard/control tests before calling it usable.
5. Make the reader launcher independent, then qualify the optional hardware upgrade.

No packages, operating systems, partitions, hotspot credentials or device
hostnames were changed as part of this backup/platform assessment.

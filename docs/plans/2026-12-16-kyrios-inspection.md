# κύριος: recovery and boot inspection

16 December 2026, America/Los_Angeles. No reboot or reimage performed by the agent.

## Owner's experimental-state policy

The owner confirmed there are no new unsaved documents and that all runtime
data on κύριος is disposable during experimental development. Rebooting or
clearing this device's experimental state does not require another preservation
confirmation. This policy is specific to κύριος; it does not authorize deleting
the workstation's source, poetry originals, or other devices' data.

The owner subsequently required preserving the initial build before wiping
the SD. Runtime disposability does **not** remove that requirement. The card
was attached to the workstation and positively identified by its original FAT
UUID and SSH identity. A complete verified image now preserves its contents.
No replacement OS or recovery kernel has been selected for flashing.

## Original SD preservation

The inserted card was `/dev/sdb`, 31,914,983,424 bytes, in a USB reader. FAT UUID
`F615-3D6A` and SSH fingerprint matched the historical activation receipt.
Its ext4 partition also contained an older Debian 12 Bookworm installation;
the active FAT config selected the bare-metal
`kyrios-nvme-wifi-2f50d7e42f6e.img`, not that Linux root filesystem.

Private preservation directory:
`/home/dylanmccapes/dev/device-backups/kyrios-20261216/sd-original/`.

* Full image: `kyrios-original-32gb.img.zst`, 682,327,633 compressed bytes.
* Raw-image SHA256: `da0656c1b43083d9161821b777eeb536d586bdbb3e0a8941c505495a42c83c86`.
* Compressed SHA256: `06d73c86174d96acb79d5e0e12a114760903fb7e8c602fe00784cea628b5dc73`.
* Separate complete FAT archive, active configuration, partition inventory,
  and nine extracted kernel images (including the older backup variant).

Both partitions were unmounted before imaging. All source bytes were hashed
during capture; the stored image was independently decompressed and matched
by length and hash. A further image check precedes the explicitly requested
wipe. The original source and poetry files on the workstation and the board's
NVMe are outside the wipe scope. No bootable replacement card is produced by
clearing the old card. Exact full-image restoration requires at least the
original byte capacity; the proposed 8 GB card needs a separate boot-files
provisioning step.

The requested wipe completed all zero writes and `fsync`; the OS subsequently
showed no remaining partitions on this card. The complete zero readback remains
**unverified**: administrator authorization expired and both readback requests
timed out. `wipe-write-complete.json` records this distinction. Do not describe
the wipe as fully readback-verified until `wipe-result.json` contains PASS.

The separately inserted `gadget-current` card is `/dev/sda`, 31,719,424,000 bytes,
with boot UUID `F93E-BA17` and root UUID
`f763c323-c5c8-4ec8-9a3d-461b6c03b73a`, matching the earlier live inventory.
It was unmounted, not wiped. A full provenance image is queued but not yet
created; the earlier partial live backup remains available. The owner confirmed
32 GB for gadget, 64 GB for talent, and 8 GB for κύριος.

The shared USB reader negotiated 5000 Mbit/s. Observed initial read speed was
about 87 MB/s and zero-write speed about 38 MB/s; another USB 3 port alone is
not evidence of an improvement. Lightbringer's built-in slot remains an option
for the next backup. No disk I/O task remains running after the authorization
timeouts.

## What is established

The owner connected κύριος directly to the workstation by Ethernet and has a
local keyboard. The workstation reports physical carrier on `enp0s31f6`.
The existing `Wired connection 1` profile was inactive. Activating it assigned
the workstation `169.254.65.208/16`; the default route remains on its existing
Wi-Fi connection. The wired profile still has autoconnect disabled.

The documented target `169.254.42.1` did not answer the SSH host-key probe;
neighbor discovery marked that address failed. No κύριος SSH service appeared
in the bounded mDNS query. This does not establish that the board has failed:
its current image, network address and local screen still need confirmation.

The owner subsequently reported **“Wi-Fi waiting for an address or SSH
startup”** from the board. In the current source this identifies the
`KYRIOS_WIFI` build: `CNetSubSystem` selects `NetDeviceTypeWLAN`, and that branch
does not start the Ethernet link-local service. The build reads credentials
from `SD:/wpa_supplicant.conf`. There is no runtime radio-switch or Wi-Fi editor
in the console parser. Connecting Ethernet alone cannot enable the omitted
Ethernet startup path. The status message is generic: it does not distinguish
association/DHCP failure from SSH initialization trouble, and it does not prove
that the credentials are wrong.

The owner also supplied `hostname -I; uname -a` output explicitly identifying
`heuristic-friction`, x86_64. That describes the workstation, not κύριος. No
Linux runtime or mounted NVMe root filesystem has been observed on the board.

The owner attempted the NVMe probe but could not reliably read its display:
their transcription included `nvme: 2333` and a possible `MB-256 2242` model
fragment. This is insufficient to assert a model, capacity, completed probe or
working persistence. Do not turn this fragment into a successful hardware test.

Display usability failed this basic inspection. The source sends the Circle
logger and console output to the same screen; asynchronous logs can interfere
with the console layout. This is a source-level concern to test, not a verified
diagnosis of the unreadable output. A recovery console should keep diagnostics
readable and give network/SSH initialization failures a specific visible reason.

## Source evidence, not live-device claims

The current repository describes a Pi 5 bare-metal Circle/wolfSSH build, booted
from a FAT SD partition. It is not an ordinary Linux shell. The documented
read-only console commands are `7038 eth`, `7038 nvme`, `7038 table <space>` and
`7038 read <space> <label>`.

`kyrios/system/store.c` explicitly starts a new graph in RAM at power-on.
`kyrios/pi5/board.cpp` implements an NVMe probe, while the console reports graph
storage as RAM, cleared on reboot. Physical presence of an NVMe drive therefore
does not prove persistent document storage or an NVMe Linux root filesystem.

An older Linux first-boot script also exists under `tools/`. It can partition
and format a drive; it is provisioning code, not a diagnostic. It was read but
not run. No old provisioning script should be used to inspect existing data.

The last saved sequential-image activation receipt names
`kyrios-seq-2df9f02053cd.img` and explicitly has `physical_boot_verified: false`.
That receipt alone does not identify the currently running image.

## Backup made

`/home/dylanmccapes/dev/device-backups/kyrios-20261216/` contains a private
compressed copy of `kyrios/`, `poetry_journal/`, the κύριος/Onyx documentation
and the two legacy boot helpers. Gzip integrity and full archive listing passed.
This preserves workstation source, source photographs, OCR, prior exports and
build/activation evidence. It is **not** a fresh export of the running board,
an SD image, or an NVMe backup. Repository Git history is additionally present
in the earlier Gadget checkpoint's `kyrios-os.bundle`.

## Required next checks

1. Attach the powered-off board's SD to the workstation and identify it by
   capacity and partition contents. The owner has cleared the RAM-preservation
   requirement; do not repeatedly require manual reads from the broken UI.
2. Verify the reachable SSH host identity against the recorded fingerprint
   `SHA256:8/u7CtEmTS7Ql8Rd11PaSZgJorAMD7LNO2pymY182lo` before accepting it.
3. If bare-metal, after restoring access inspect the address tables and trace
   record through the audit interface and repeat the NVMe probe over SSH. A
   pre-reboot live graph export is optional under the owner's experimental policy.
4. If Linux, inspect block devices, mounted root/boot/data filesystems and boot
   configuration; preserve application state before changes.
5. Before replacing the SD, preserve its actual boot files, selector, keys and
   partition layout. Inspect and back up existing NVMe data separately.

## Consequence for the 8 GB card

The owner's allocation of the 8 GB card to κύριος remains the plan. The bare-metal
boot payload is small, so capacity is unlikely to be its limiting factor, but
we have not qualified this physical card. Do not describe it as merely booting
a Linux system on NVMe until the running system and disk contents establish
that layout. A redesign must specify durable journal storage and recovery
independently of the choice of boot medium.

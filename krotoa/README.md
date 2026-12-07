# Krotoa — fogona client for the intelligence system

This is the clean Krotoa device workspace within `kyrios-os`. Krotoa is the Moto G Play 2024 (`fogona`), serial `ZL8324ZNRK`.

The previous `ottentos/krotoa` directory was already absent when this reset began on 7 December 2026. Its historical files remain at `/home/dylanmccapes/dev/evictions/-os/ottentos-krotoa`; they are not active build or installation instructions. This directory starts fresh and contains no inherited flash helpers or Safari image.

The repository previously ignored every directory named `krotoa`. That broad rule has been removed so this device's source and configuration can be versioned. Only generated artifacts, build output and caches are ignored by this directory's own rules. No commit or push was made during the assessment.

## Base system

### Local candidate prepared on 7 December 2026

The original seed remains missing. A **new 4 GiB Debian Bookworm ARM64 base** has been built here, including signed Debian security updates. It uses the verified recovered fogona kernel and matching hardware files. The additional kernel hardware patches have not yet been fully reproduced from source; this is explicitly a binary reference baseline.

Persistent outputs are in this directory, rather than an ephemeral builder volume:

- `artifacts/base-20261207-r2/krotoa-bookworm-4g.ext4`: 4,294,967,296 bytes logical size.
- `artifacts/base-20261207-r2/krotoa-bookworm-4g.sparse.img`: 488,580,872 bytes.
- `artifacts/maintenance/boot-fogona-maintenance.img`: 1,478,656 bytes, rebuilt from pinned U-Boot source with a dedicated maintenance environment.
- `artifacts/rescue-20261207/krotoa-rescue.itb`: 22,021,045 bytes, containing the verified kernel, candidate board tree and RAM-only rescue userspace.

Each output directory has a checksum manifest. `config/candidate-20261207-r2.json` records the current candidates and their status outside the ignored artifact directories. The first base candidate and its manifest remain as superseded records; revision 2 adds the standard login manager's D-Bus dependencies and mounts root by its filesystem label. These files are local; no off-machine backup or Git push is claimed. Generated images are intentionally ignored by Git.

Local validation passed: artifact hashes, FIT component extraction, a byte-identical sparse-to-ext4 round trip, filesystem checks, cleared machine/SSH host identity, and a public-key SSH round trip between ARM64 userspace programs under QEMU. Evidence is in `evidence/validation/`. The emulator registration is temporary and was removed after each build/test. [QEMU's configuration source](https://github.com/qemu/qemu/blob/master/scripts/qemu-binfmt-conf.sh) documents preserving program names, which the BusyBox applet test requires.

**Nothing has been installed or boot-tested on Krotoa.** At the last inventory, serial `ZL8324ZNRK` was absent from both the workstation USB bus and fastboot; Herrij also saw no phone. The user's report that fastboot showed “USB connected” did not establish host enumeration. After exiting fastboot, the user reported “Linux boot then black.” That was the pre-existing installation; its exact failure is not diagnosed. Return to Motorola fastboot and establish USB enumeration before testing the new candidate. Do not treat the files above as a qualified installation bundle.

The maintenance U-Boot does not load an installed filesystem automatically and has fastboot flashing support disabled. Its host-download boot path extracts and hash-checks the rescue FIT into U-Boot's allocated memory buffers. This path is compiled and packaged, but still requires a physical RAM-boot test. The rescue init mounts only memory-backed/system filesystems, exposes local USB serial and key-only SSH at `172.16.43.1`, and does not mount phone storage. It generates fresh temporary host keys on each rescue boot. The workstation side uses `172.16.43.2/24` once that USB network exists.

The installed base uses standard systemd services for USB maintenance, SSH host-key generation and power-key shutdown. The recovered guarded charger module is present but automatic loading is held until Krotoa's actual gauge is identified. Rescue contains the two matching gauge/charger modules for explicit inspection. Charging, power buttons, panel/touch, Wi-Fi and repeated boots are all **pending physical validation**. No normal disk-boot configuration has been produced because Krotoa's current partition identity has not been read.

The next step is `tools/probe_phone.py`, which lists USB devices and sends bounded, read-only fastboot queries only when the exact Krotoa serial is present. Then RAM-test maintenance/rescue, record the actual hardware and partition map, and complete the hardware gates before installing the base. No application or Safari media was copied into this image.

Build sources are in `tools/`, `rootfs/`, `rescue/` and `config/`. Builders use only this workspace as their writable mount. `build_base.sh` creates Bookworm userspace; `finalize_base.py` packages ext4/sparse files; `build_maintenance.sh` rebuilds the pinned bootloader; `build_rescue.py` packages the RAM rescue. The finalizers deliberately refuse to overwrite an existing candidate. Failed build/test attempts remain recorded alongside the passing results.

The intended starting point is the original **4 GB Linux rootfs seed** and reusable fogona-specific hardware support. The historical seed `kangaroo-rootfs-4g.sparse.img`, SHA-256 `c23a2e1152049d06e29ea41f962297e7f7a95bbd2939a9c330b3715a86f5d466`, is still missing. Recover that exact artifact or reconstruct a small, clearly identified replacement from documented sources. The recovered 16 GiB Reef/Safari image is a different artifact.

Hardware inputs may include the demonstrated board kernel, U-Boot, device tree, firmware, and display/touch/charging/button support. Import each needed input into this project with its source and checksum. Kangaroo Park stays a read-only reference. Per-phone partition identity and machine keys belong to the installation, not a shared image.

The [minimal fogona plan](/home/dylanmccapes/dev/reports/FOGONA_MINIMAL_LINUX_PLAN_20261207.md) describes the build and hardware gates. Its workspace is this directory, inside the overarching intelligence-system repository.

## First and only initial application: Rabbit Hole

Application source remains at [rabbit_hole](/home/dylanmccapes/dev/rabbit_hole). Do not copy or fork it into this device directory.

The phone needs to let the user enter a search, browse ddgr results, open a result, save a bookmark into a named rabbit hole, and reopen saved bookmarks. Saving a bookmark must not wait for model inference. Keep a local readable cache and pending operations so a lost connection does not discard user work.

Herrij relays application traffic to this workstation. The workstation runs ddgr/backend work, the authoritative bookmark store, and `qwen3:8b`; the phone presents the application and cached state. Qwen enriches saved material asynchronously. Gadget remains a separate Koine-reader client of the same system.

## Existing code versus remaining work

The current desktop app already has ddgr search, SQLite bookmarks and Qwen graph enrichment. `rabbit_hole.forward` provides Herrij's TCP relay. However, `krotoa_client.py` is currently a receive-and-print client, and the server accepts only hello/ping control messages. It is not yet an interactive phone application.

The next application work is a small request/response interface for search, opening a hole, saving and listing bookmarks, plus a phone interface. Use request IDs and acknowledged, repeatable bookmark operations; sending bytes alone is not proof that a bookmark was saved. Keep the existing desktop UI usable while exposing those same operations. The present single-client event connection must not be represented as a multi-device reader service.

## Delivery order

1. Recover/reconstruct the small Linux base and reproduce the required board support.
2. Prove boot, charging, power-button shutdown, touch/display and USB maintenance on Krotoa.
3. Add Rabbit Hole's interactive client/API and verify a search → bookmark → reopen round trip through Herrij.
4. Verify disconnect/reconnect, retained bookmarks and asynchronous Qwen results.

OS artifacts and test receipts belong here. Application code belongs in `rabbit_hole`; router configuration belongs in [herrij](/home/dylanmccapes/dev/kyrios-os/herrij/README.md). No device was installed or changed during this reset/assessment.

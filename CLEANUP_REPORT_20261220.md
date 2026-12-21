# Cleanup report — 2026-12-20

**Executed following the owner's instruction to clean up, retain one backup
image, and handle Star Learning's Git storage.** No device was flashed,
rebooted or reconfigured. Full-system images are now limited to one per device;
small bootloader/recovery kits and unique personal/source data are separate.

## Results

| Item | Result |
| --- | --- |
| Obsolete artifacts and extracted/build trees | **25.68 GiB removed** across 30 explicit paths. Some root-owned directories had incomplete pre-delete size measurements, so this is a recorded lower bound. |
| Star Learning `.git` | **53.44 → 2.09 GiB**; 51.35 GiB of Git allocation reclaimed. |
| Unique old stash content | One **48.41 GiB compressed asset archive** outside Git. This occupies real space; the Git reduction is not the net disk saving. |
| Stopped builder containers | **17 removed**, after inspecting changes and preserving metadata/logs. Pinned images, live containers, volumes and bind-mounted files were retained. Docker reported about 2.49 GB in these disposable writable layers. |
| Overall filesystem free space | About **202 → 233 GiB**, or **roughly 31 GiB more free**, after keeping the asset archive and compact recovery inputs. This is rounded `df` output, not an exact allocation sum. |
| Source history and work in progress | Published commits, all **26 unpushed commits**, the index and existing tracked edits preserved. No branch rewrite or force-push. |

The initial inventory is preserved privately as
`../device-backups/cleanup-20261220/initial-cleanup-review.md`. This report now
records the completed work rather than the earlier deletion proposals.

## One retained full-system image per device

Paths in this table are relative to `/home/dylanmccapes/dev`.

| Device | Retained image | File size |
| --- | --- | ---: |
| krotoa | `kyrios-os/krotoa/artifacts/krotoa-0.0.1/krotoa-0.0.1.sparse.img` | 493.54 MiB |
| reef | `star_learning/kangaroo_park/device_build/linux/artifacts/kangaroo-rootfs-reef-recovered-16g.sparse.img` | 8827.26 MiB |
| kyrios | `device-backups/kyrios-20261216/sd-original/kyrios-original-32gb.img.zst` | 650.72 MiB |

Hashes are recorded in [the retained-backup manifest](krotoa/config/retained-backups.json).
Each retained file was hashed before cleanup. These are **historical recovery
baselines**, not snapshots of subsequent on-device edits. They are not
interchangeable between handsets or boards. The original κύριος card image is
compressed to about 651 MiB; it is not consuming 32 GiB.

Small recovery material retained:

- Krotoa maintenance bootloader, disk bootloader/flasher and latest retained
  `rescue-20261212-ssh-recovery` kit.
- Reef's **UFS-fixed** rescue and kernel under
  `../device-backups/reef-touch-20261219/artifacts/`.
- Verified board/module/firmware reference and recovery source/tooling, including
  `krotoa/build/uboot-maintenance` (`mkimage`/`dtc`).
- Operator access evidence, compact private modem/configuration inputs, and
  original Gadget file/source backups. These are not additional OS images.

The old `reef-key-rescue-current.itb` was removed because its kernel predates
the UFS fix; the fixed rescue is retained separately. The historical key-rescue
builder still pins old source inputs: do not regenerate it and assume its
“current” filename means it includes the fix.

## Artifact deletions

The allowlist was checked against mount points and retained-image hashes.
No wildcard deletion of source trees or factory/calibration partitions was
performed. Paths below are relative to `/home/dylanmccapes/dev`.

| Removed path | Recorded allocated size |
| --- | ---: |
| `kyrios-os/krotoa/artifacts/base-20261207/krotoa-bookworm-4g.sparse.img` | 464.26 MiB |
| `kyrios-os/krotoa/artifacts/base-20261207-r2/krotoa-bookworm-4g.sparse.img` | 465.95 MiB |
| `kyrios-os/krotoa/artifacts/base-20261207-r3/krotoa-bookworm-4g.sparse.img` | 466.04 MiB |
| `kyrios-os/krotoa/artifacts/base-20261207-r4/krotoa-bookworm-4g.sparse.img` | 466.04 MiB |
| `kyrios-os/krotoa/artifacts/krotoa-0.0.1/krotoa-0.0.1.ext4` | 562.20 MiB |
| `kyrios-os/krotoa/artifacts/cellular-stock-inspection-20261208/vendor-b-base-unmerged.img` | 534.21 MiB |
| `kyrios-os/krotoa/artifacts/installation/kangarookrotoa-20261210/rootfs.tar.gz` | 778.46 MiB |
| `kyrios-os/krotoa/artifacts/installation/pre-bookworm-20261207/old-rootfs.tar.gz` | 284.10 MiB |
| `star_learning/kangaroo_park/device_build/linux/recovery/reef-rootfs-files-20261206.tar` | 8848.76 MiB |
| `kyrios-os/krotoa/artifacts/installation/boot-b-bookworm-r1-padded.img` | 1.41 MiB |
| `kyrios-os/krotoa/artifacts/installation/boot-b-bookworm-r2-padded.img` | 1.41 MiB |
| `kyrios-os/krotoa/artifacts/installation/boot-success-preinstall-fixture/fixture-validation/fixture.img` | 0.04 MiB |
| `kyrios-os/krotoa/artifacts/installation/boot-success-20261208/fixture-validation/fixture.img` | 0.04 MiB |
| `kyrios-os/krotoa/artifacts/boot-20261207-r1/boot-b-krotoa-bookworm.img` | 1.41 MiB |
| `kyrios-os/krotoa/artifacts/boot-20261207-r2/boot-b-krotoa-bookworm.img` | 1.41 MiB |
| `kyrios-os/krotoa/artifacts/rescue-20261207/krotoa-rescue.itb` | 21.00 MiB |
| `kyrios-os/krotoa/artifacts/rescue-20261207-r2/krotoa-rescue.itb` | 21.57 MiB |
| `kyrios-os/krotoa/artifacts/reef-key-rescue-current.itb` | 21.01 MiB |
| `star_learning/kangaroo_park/device_build/linux/recovery/reef-rootfs` | 8855.52 MiB |
| `kyrios-os/krotoa/artifacts/godot-workbench-4.3/host-check` | 820.22 MiB |
| `kyrios-os/krotoa/artifacts/cellular-stock-inspection-20261208/vendor-base-files` | 949.42 MiB |
| `kyrios-os/krotoa/artifacts/wifi-incident-20261208/extracted` | 190.84 MiB |
| `kyrios-os/krotoa/artifacts/wifi-debian-firmware-20261208/extracted` | 60.05 MiB |
| `kyrios-os/krotoa/artifacts/workstation-firefox-20261208-kvAmRc` | 21.93 MiB |
| `kyrios-os/krotoa/build/uboot-boot-20261207-r1` | 150.91 MiB |
| `kyrios-os/krotoa/build/uboot-boot-20261207-r2` | 150.92 MiB |
| `kyrios-os/krotoa/build/uboot-krotoa-disk-0.0.1` | 150.86 MiB |
| `kyrios-os/krotoa/build/uboot-krotoa-flasher-0.0.1` | 150.86 MiB |
| `kyrios-os/krotoa/build/obj-0.0.1-krotoakernel` | 1355.61 MiB |
| `kyrios-os/krotoa/build/rootfs` | 497.93 MiB |

Before removal:

- The raw Krotoa image was stream-expanded/compared against its retained sparse
  image across all **2,147,483,648 logical bytes**. Expanded SHA-256:
  `41ffe152b8639204bf8fe5bc98b8c774e3d50b27fcc9aebf07adcaa820b1bd79`.
- GNU tar compared the old Reef extraction against its export archive, including
  ownership, ACLs and extended attributes; it exited successfully. The retained
  sparse image matched its recorded SHA-256.
- **1,011 compact hardware-reference files** passed their manifest hashes.
- Modified U-Boot source and four untracked board environment files were
  preserved; the live source checkout was kept.
- Kernel object-tree configuration, `Module.symvers` and release metadata were
  saved; the current prepared kernel/module tree was kept.
- Unique non-cache Godot host-test files were saved in a **25,939-byte archive**;
  the packaged source, source patch and useful evidence remain.
- Stock firmware/configuration was retained compactly before removing the bulk
  vendor extraction and inspection image.
- Old full installed-system backups were reduced to the exact firmware/radio
  builder input subset plus small private configuration/source preservation.

The private per-path deletion receipt is
`../device-backups/cleanup-20261220/artifact-deletions.json`.

## Star Learning Git issue: cause and resolution

The 53.44 GiB object store was dominated by one stash:

`43653551cc3f2c7354f1a62b19f56528316f49c3` — `On master: wip before media-strip rewrite`.

Its untracked-file parent captured enormous Unity/generated meshes, media,
research scans, delivery archives and old phone build images. Reachability
analysis found about **72.68 GiB of logical stash-only blob content**. Normal
published history accounted for about 2.16 GiB logical, with roughly 0.092 GiB
more in the unpushed branch. This was primarily a stash retention problem,
not a need to rewrite shared published commits.

The stash contained many files absent from the current working tree. Deleting
it blindly would have lost source and museum/reconstruction evidence. Instead:

1. Archived **39,395 unique stash-only blobs** as deduplicated plain payloads,
   with manifests for the worktree, index and untracked trees, and tracked
   change patches. Blobs reachable from the unchanged source history remain
   available from that repository.
2. Intentionally omitted the two obsolete full OS seeds under
   `device_build/linux/artifacts/`, consistent with the one-image policy.
   Their old paths/IDs are recorded as omissions; they cannot be restored from
   this archive.
3. Read every archived payload back and verified its Git blob identity, then
   checked the complete compressed stream and archive SHA-256.
4. Removed the old stash reference and ran ordinary Git garbage collection.
   No branch history rewrite, remote change or force-push was needed.
5. Verified `git fsck --full --no-reflogs`, unchanged branch IDs, all 26 local
   commits, unchanged index and unchanged pre-existing tracked edits. Git's
   automatic abbreviated diff IDs shortened after collection; content and
   binary patch data remained the same.
6. Added `.gitignore` entries for large recovery/build outputs, generated Unity
   meshes/scenes, raw Safari frame packages, delivery archives and bulk research geometry/scans. Normal
   source files remain trackable. The ignore change is left as an ordinary
   working-tree edit, not mixed into the owner's existing commits.

### Preserved asset archive and recovery

Archive:

`/home/dylanmccapes/dev/device-backups/cleanup-20261220/star-learning-stash-assets.tar.zst`

- Compressed bytes: **51,976,173,760** (48.41 GiB).
- Unique payload bytes verified: **76,796,339,506**.
- SHA-256: `989856a8b4cb7262df33f1f63717e80a0eb6997a1194e72551d1d4fdefd4ebd0`.
- Contains **no** payload for the two intentionally retired OS seed images.
- Stored privately outside Git; it is a cold source/asset archive, not a boot
  image or another copy of the current installed Linux system.

A single-file recovery helper is included. It requires only Python 3, Git and
zstd already installed on the workstation. It refuses to replace an existing
output or restore an intentionally retired image:

```sh
python3 /home/dylanmccapes/dev/device-backups/cleanup-20261220/restore_stash_file.py \
  --tree untracked \
  --path kangaroo_park/animal_reconstructions/ankylosaurus/tools/build_bone_library.py \
  --output /tmp/recovered-build-bone-library.py
```

That recovery was tested to a temporary file and its original blob ID checked;
no old source was overlaid onto the live working tree. The helper also supports
`--tree worktree` and `--tree index`. For a symlink it recovers the target as
plain text for inspection, without creating the link automatically.

This archive is deliberately retained because it is the only preserved copy of
substantial unique asset work. The connected external backup disk had only
about 45 GiB free, insufficient for this 48.41 GiB archive, so it was not moved
there or split across devices. Further net savings would require relocating it
to a sufficiently large archive disk or explicitly deciding which old assets
can be discarded.

## Tooling adjusted for the retained files

- `import_hardware.py` now verifies the compact retained bundle by default.
  Importing a different recovered filesystem requires an explicit `--source`;
  it no longer depends on the deleted 8.65 GiB extraction.
- The legacy Krotoa builder reads a **48.84 MiB private hardware/configuration
  bundle** at `artifacts/reference/krotoa-hardware-recovery.tar.gz` instead of
  a 778 MiB full installed-system backup. It still needs modernization before
  it is a clean reproducible base build.
- Historical R4 installers and validators now explain that their old inputs
  were retired and point to the retained-backup manifest. Install paths fail
  before contacting or writing a device.
- Rescue generation explains when a fresh userspace staging tree must be
  prepared instead of assuming the removed staging directory still exists.

Checks passed: Python syntax; hardware manifest validation; compact builder
input presence; retired-input guards; source-safe ignore rules; archive
readback and single-file restore; Git integrity; preservation of branch/index/
existing tracked edits. No hardware functionality is claimed from these host
cleanup checks.

## What remains intentionally

- About **3.1 GiB** under Krotoa artifacts and **3.9 GiB** under its build tree.
  These include models, retained app/source bundles, kernel/U-Boot source,
  matching prepared kernel inputs and small recovery tools.
- Qwen/Whisper model weights: the 1.7B model is a RAMBLE fallback, not an unused
  OS image. They were not deleted or copied into another image.
- Current scientific/personal content, current app assets, original card/source
  provenance and running unrelated services were not purged.
- Pinned Docker builder/recovery images were kept. Broad image/volume pruning
  was not used.

## Deployment direction after cleanup

Normal Linux boots preserve their installed filesystem. Ordinary app updates
should use Git/SSH and a small per-device `startup.sh`, Python
`requirements.txt`, OS package list, inspectable scripts/Makefile and systemd
units. First provisioning and explicit updates can invoke that setup script;
normal boots should start already installed apps offline, without package
upgrades, downloads or rebuilds. Private state and large content/models stay
outside app releases.

This cleanup did not change device boot behavior or pretend the unified setup
scripts already exist. Completing/testing those setup entry points remains
separate implementation work. Full imaging is reserved for initial installation
or unrecoverable OS recovery, with one baseline per hardware/OS variant.

Private execution receipts and preserved small inputs are under
`../device-backups/cleanup-20261220/`, including `cleanup-summary.json`,
`artifact-deletions.json`, `stash-retired.json`, `stash-archive-verification.json`,
`restore-test.json`, `cleanup-checks.json` and Docker metadata/logs.

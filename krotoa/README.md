# Krotoa — fogona client for the intelligence system

This is the clean Krotoa device workspace within `kyrios-os`. Krotoa is the Moto G Play 2024 (`fogona`), serial `ZL8324ZNRK`.

The previous `ottentos/krotoa` directory was already absent when this reset began on 7 December 2026. Its historical files remain at `/home/dylanmccapes/dev/evictions/-os/ottentos-krotoa`; they are not active build or installation instructions. This directory starts fresh and contains no inherited flash helpers or Safari image.

The repository previously ignored every directory named `krotoa`. That broad rule has been removed so this device's source and configuration can be versioned. Only generated artifacts, build output and caches are ignored by this directory's own rules. No commit or push was made during the assessment.

## Base system — installed 8 December 2026

**Current bring-up status:** Bookworm is recovered, with USB login and a physically confirmed readable console. RAM rescue found a clean filesystem and an unchanged boot partition. The installed system then booted without any startup-file changes, and a subsequent ordinary warm restart with the modem left offline succeeded. Saved-time restoration worked on both boots, with no failed systemd services. The earlier black/no-USB restart remains unexplained; it is not established that the clock setup or radio caused it. R3 reuse remains held while that intermittent reset failure is investigated and a diagnostic-helper bug described below is incorporated into a new package. The existing system is running; no base reinstallation was needed.

**Debian GNU/Linux 12 (Bookworm), ARM64, is installed and boot-tested on Krotoa.** The operator confirmed a readable console. Key-only USB SSH works, standard login/USB/SSH services are active, and no systemd units were failed during verification. A normal restart returned to the installed system with a different boot ID. Motorola subsequently confirmed slot B successful and bootable.

This is a minimal console base. No Rabbit Hole client or Safari application is installed. The kernel is the verified recovered `7.3.0-rc4-kangaroo-fogona+` binary with Krotoa's CW2217 board tree. The extra hardware patches have not yet been fully reproduced from source. U-Boot and Bookworm userspace were built in this workspace; Kangaroo Park was a read-only hardware reference.

### Retained artifacts and identity

- `artifacts/base-20261207-r4/krotoa-bookworm-4g.ext4`: the clean 4,294,967,296-byte seed. SHA-256 `6d7b71b42fd3fa29b083f82259fa40e409ddebf299a78ac70624c06424a49819`.
- `artifacts/base-20261207-r4/krotoa-bookworm-4g.sparse.img`: 488,670,984 bytes. SHA-256 `d80b32294f33da17d83a015143ce8aebfe268b49988ced38e3bd2a5b71311fb7`.
- `artifacts/boot-20261207-r2/boot-b-krotoa-bookworm.img`: 1,478,656 bytes. SHA-256 `786fa29dd9d95f251991d956b52ccedd829d7bf4fec5fd0ae261f7fa68bfc21b`.
- `artifacts/board-20261207-cw2217/`: the matched CW2217 board tree, including Krotoa's serial number.
- `artifacts/rescue-20261207-r2/`: the physically tested RAM rescue, with warm restart, filesystem tools, and USB SSH.
- `artifacts/maintenance/`: the separately tested RAM maintenance bootloader. It has no automatic disk boot and cannot flash partitions.

Each artifact directory has a checksum manifest. `config/candidate-20261207-r4.json` preserves the build-time catalog, while `config/installed-20261208.json` records installation and qualification. Build manifests retain their original candidate status; they are not rewritten to erase the testing history. Generated images are kept on local disk and ignored by Git. Their presence is not an off-machine backup.

The full 4 GiB seed and the full 96 MiB boot partition were read back from the handset and matched their expected hashes. The filesystem was then expanded inside the existing userdata partition, with an offline filesystem check. About 49.3 GiB is free. `/etc/default/locale` was subsequently added with `LANG=C.UTF-8`; it is also included in the source overlay for future builds.

Userdata identity is `PARTUUID=ca656aaf-7ddd-7711-dcdd-50735f45bdf1`; `boot_b` is `PARTUUID=4e175751-08ef-3b45-e032-b418170390e3`. They appeared as `/dev/sde27` and `/dev/sdf16` during this installation. Resolve identities each session instead of assuming device letters. The normal U-Boot environment checks userdata's identity before loading the kernel and board tree.

### Access, restart and recovery

The phone exposes `172.16.43.1/24` over USB. Configure the workstation side as `172.16.43.2/24`, with no default route. The USB serial is `ZL8324ZNRK`; host/device MAC addresses are `02:4b:52:43:00:02` and `02:4b:52:43:00:01`. The initial operator's SSH public key is installed, password authentication is disabled, and the installed system generated its own persistent host keys.

The validated workstation host-key file is `artifacts/installation/bookworm-known-hosts-20261208`. Use `StrictHostKeyChecking=yes` with that file for this installation. RAM rescue generates separate temporary keys on each boot; its known-host files must not replace the installed-system identity.

**Keep restart mode `warm`.** The kernel command line and `rootfs/etc/tmpfiles.d/krotoa-reboot.conf` select it. A cold reset previously resulted in black/no USB. Normal `systemctl reboot` was tested; `systemctl reboot --reboot-argument=bootloader` also returned to Motorola fastboot without a button press. The optional argument is documented by [Bookworm's systemctl manual](https://manpages.debian.org/bookworm/systemd/systemctl.1.en.html). Standard logind watches the power key and is configured for shutdown; physical power-button shutdown on this Bookworm installation remains untested.

Before replacement, all old root filesystem files were archived with ACLs/xattrs, alongside the complete boot partition and partition metadata, under `artifacts/installation/pre-bookworm-20261207/`. Every backup hash, the complete compressed archive, and the raw boot image were verified. This is a file-level root backup, not a full userdata sector clone. Older console-repair rollback files also remain under `artifacts/diagnostics/black-screen-20261207/rollback/`.

The boot-success helper changes only slot B's GPT success bit and the corresponding CRCs in both GPT copies. It is compiled against exact, validated handset preimages; it cannot edit arbitrary disks or switch slots. Host fixtures verified rejected identities/corrupt metadata, idempotence, and all changed bytes. On-device readback matched the independent fixtures, and Motorola reported `slot-successful:b: yes`, `slot-unbootable:b: no`. Sources are in `tools/boot_success/`; before-images and binaries are in `artifacts/installation/boot-success-20261208/`. No misc partition update was used.

### Charging progress and remaining hardware work

Conservative charging passed an initial console test. The new `cw2217_readonly` module reads the CW2217 afresh, propagates read errors, verifies the existing profile and never writes calibration. `krotoa_charger` derives from the pinned SC89890H-capable driver, caps input at 500 mA, charge current at 480 mA and regulation at 4.208 V, and checks fresh pack temperature every second. Charging is allowed at 15–40°C, with restart restricted to 17–38°C. The old `bq25890_charger` module remains blacklisted.

The old cached sensor could not enable charging. Unbinding the fresh sensor automatically unbound the charger and cleared its hardware charging-enable bit; rebinding restored operation. A 24-sample, two-minute test averaged **+107.08 mA into the battery**, with 23 positive readings and one −92.48 mA reading. Pack temperature was 30.5–31°C and displayed capacity remained 42%. This establishes net charging during that console sample, not a complete charge cycle or adequate power under every workload. The limited USB input can be insufficient during heavier radio activity. A software guard cannot switch off a charger that no longer accepts I²C writes; independent hardware protection remains necessary.

The first restart loaded both modules automatically and verified the guard was enabled. Sources, shared policy tests, builder scripts and package manifests are retained here. The stock kernel was compiled only to prepare matching module symbols; the installed recovered kernel was **not replaced**. `artifacts/hardware-20261208-r1` retains the initial tested module package. R3 contains the same module binaries, board R2 and the time setup, now observed restoring saved time after recovery and an ordinary warm restart. `evidence/charging-observation-summary-20261208.json` and `charger-sensor-removal-20261208.log` contain the earlier measurement and removal results.

**Diagnostic correction after restart:** the charger moved from I²C adapter 0 to adapter 2 because device-probe order changed. The old `/root/read-charger` incorrectly assumed `/dev/i2c-0`, so its read timed out on a camera controller. This was a diagnostic-addressing bug, not evidence that the charger's own driver had stopped responding. The corrected helper matches the exact charger device-tree node before opening its adapter and refuses missing or ambiguous identity; it does not scan any buses. Six host fixture cases passed, and its register read on Krotoa's adapter 2 succeeded. It is installed at `/root/read-charger`, with the previous binary preserved as `/root/read-charger-fixed-bus-r1.bak`. The immutable `artifacts/charger-diagnostic-20261208-r2/` holds its binary, source and checksums. Historical hardware packages still contain the old helper and must not be used to replace it.

After this recovery, twelve fresh battery readings at five-second intervals were all positive, averaging **+117.23 mA** into the battery (range +53.12 to +146.24 mA), at 30°C. The modem stayed offline and no systemd services failed. This short console observation is recorded in `evidence/restart-charge-summary-20261208.json`; it does not establish charge performance under radio/application load. `config/recovered-20261208.json` records the current qualification without modifying the earlier failure receipt.

The console is physically confirmed and the touchscreen registers as an input device, but touch interaction has not been physically checked in Bookworm. Logind is watching the power button. Wi-Fi has no interface yet. The boot log includes missing GPU, Bluetooth, modem/IPA and video firmware and several board-driver errors; their presence does not prevent the verified console/USB boot. Audio, camera, cellular/SIM, graphics acceleration and suspend are not qualified.

The RTC reports a raw 1970-era date. A test of the standard `allow-set-time` board property changed its error from `ENODEV` to `EPERM`: the SPMI controller denies Linux writes to the RTC control register. Board R2 removes that test property. Debian's `systemd-timesyncd` 252.39 package was installed, matching the existing systemd libraries, and its saved-time file was seeded from the workstation. A small udev rule and service ordering override restore the saved time after RTC initialization. The service restored 09:01:59 UTC on the recovered boot, then 09:22:34 UTC on the following ordinary restart. Both restorations are recorded in the boot journals. Network time synchronization remains untested. The saved file is a lower-bound date, not an accurate clock across time spent powered off. See the [Debian timesyncd manual](https://manpages.debian.org/bookworm/systemd-timesyncd/systemd-timesyncd.8.en.html).

Wi-Fi is not operational yet. The handset's own signed modem firmware was copied from its read-only `modem_b` partition into a private test directory. Without support services it stalled; with Bookworm's RMTFS and TFTP helpers, and an explicit mapping of `fsg` to this handset's `fsg_b`, the modem remained running and exposed its QMI services. RMTFS ran with `-r`; hashes of `modemst1`, `modemst2`, `fsc` and `fsg_b` matched before/after. No calibration partition was rewritten. The next identified blocker was Bookworm TFTP helper 1.0 rejecting `/readonly/vendor/firmware_mnt/image/wlanmdsp.mbn`. Unmodified upstream `tqftpserv` at `eb4b9a04ff92d2753ededf32cc3b6ed287f6e29b` supports that path and has been built for Bookworm, but has not yet run on the phone. No Wi-Fi credentials, APN, mobile data or persistent radio-startup service were configured.

All radio test services were stopped and the modem was offline before the failed restart. A later successful warm restart followed a boot in which the modem was never started. This does not by itself establish a radio-related cause. The boot partition, GPT successful flag and userdata partition layout were not changed during this bring-up or recovery. The per-file rollback directory on the phone is `/root/krotoa-hardware-rollback-20261208`; R3 also saved `/root/krotoa-hardware-r3-rollback-20261208`.

Recovery evidence is in `evidence/restart-*`. The offline filesystem check passed all five stages; the full boot partition still matched `cb7c98ba10276b7f86951ebdde1fceb2299ae6cb63708eccce9ecb77f258088b`. The failed restart's last journal showed an orderly shutdown and no subsequent installed boot record. Archived pstore text was from an older boot, so it was not treated as evidence of the latest failure. Installed journals and startup files were preserved under `artifacts/diagnostics/restart-20261208/installed-logs-and-startup.tar.gz` (SHA-256 `18eec5c0d74c335251ded1a4572ab768e1efc0df07d49057ace944dec959a8e9`). These local artifacts are not an off-machine backup. The successful recovered boot was `31daebc7-5883-4f0a-8fe5-186232f74d59`; the ordinary restart reached `4f3ff213-8531-414e-a3bf-3d61b24aa922`. No clock override, board tree, kernel, or installed service was reverted to obtain these boots.

### Installation and recovery history

The original small Kangaroo rootfs seed remains missing. The old installed system was a copied Forky/Safari filesystem whose fstab referenced Reef's partition UUID. Before replacing it, the console repair restored the verified kernel, corrected fstab, disabled the inherited Safari/viewer/audio services, and established warm restart. That interim repair was not Bookworm. Its receipts remain in `evidence/console-*` and `evidence/standard-warm-reboot-20261207.json`.

Motorola accepted `erase userdata` but refused the subsequent sparse flash with `flash permission denied`. The RAM rescue then installed the raw filesystem and boot image with complete readback verification. The failed attempt is retained in `evidence/bookworm-install-20261208T075954Z.json`; the successful direct write is in `evidence/bookworm-rescue-install-20261208T080232Z.json`. `tools/install_bookworm_r4.py --install` is disabled so the refused route cannot be repeated accidentally. The current pinned rescue installer uses boot R2 and stops on mismatched identity, images or rollback files.

Boot R1 had a literal `${rootuuid}` nested inside `linux_args`. U-Boot does not recursively substitute that value before passing it to Linux. R2 renders the partition UUID at build time and checks the actual compiled environment. R2 first booted the installed Bookworm filesystem from RAM, was then written to `boot_b`, passed full boot-partition readback, and passed a normal installed restart. The operator's earlier `dist_err_worker` report was not sufficient to identify the failure by itself: a `dsi_err_worker` message also appears in the subsequently working boot.

Build sources are in `tools/`, `rootfs/`, `rescue/` and `config/`. All builder output stays under this directory. The pinned Docker toolchain builds without host sudo. `build_base.sh` prepares Bookworm; `finalize_base.py` creates ext4/sparse images; `build_board.py` prepares the board tree; `build_disk_boot.py` builds the disk bootloader; `build_rescue.py` builds the RAM rescue. Builders refuse to overwrite existing release outputs. Failed attempts and superseded candidates remain separate from the installed release.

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

OS artifacts and test receipts belong here. Application code belongs in `rabbit_hole`; router configuration belongs in [herrij](/home/dylanmccapes/dev/kyrios-os/herrij/README.md). The initial reset assessment made no device changes; the subsequent, separately recorded console recovery above did.

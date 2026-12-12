# Krotoa hotspot, power, and write-path review

Date: 2026-12-12  
Target: Motorola fogona / Krotoa (`ZL8324ZNRK`)

## Current recovery state

The handset is running Linux and exposes the expected USB maintenance gadget:

- host side: `enx024b52430002`, `172.16.43.2/24`
- device side: `172.16.43.1/24`
- USB serial identity: `Krotoa_fogona_Linux_maintenance_ZL8324ZNRK`
- TCP/22 responds and presents host-key fingerprint `SHA256:uQ8l+2ywGq1S6CQ4tidoMsxSEbdXjowXHTbldMWdw6M`

The stored 8 December host-key record contains a different key, so it was not
silently trusted. The current workstation key (`SHA256:B6S6thplHiSe2zjmbO2TqslQaNQyu1sHJsLuNsutWqs`)
is not authorized by the running image. The old image/build key
(`SHA256:J1PeOXFZyfDKpCqbytQ0Yg0iOsAQQ2trey3Ns9s0qZA`) is the rotated key and
must not be reused. Historical copies remain under `artifacts/installation/`
for evidence and are not valid release inputs. SSH recovery therefore needs a RAM-rescue boot or a local
console step; no disk write has been made during this review.

## Hotspot findings

The intended architecture is sound: NetworkManager owns `wlan0`, iwd is the
Wi-Fi authentication backend, and `krotoa-hotspot` is a 2.4 GHz WPA2 AP with
`10.42.0.1/24` shared routing. `krotoa-home` is disabled at boot so it cannot
steal the AP interface. The modem's private rmtfs storage is validated before
the modem is started.

Two reliability issues need correction before calling the hotspot production
ready:

1. `krotoa-hotspot.service` is `Type=oneshot` with `RemainAfterExit=yes` and
   `Restart=on-failure`. Once `nmcli connection up` succeeds, systemd considers
   the unit permanently active; `Restart=` cannot repair a later AP drop.
2. The generated profile is copied from a backup tarball rather than being a
   reviewed, secret-free source profile. That makes rebuild provenance and
   credential rotation harder to audit.

For low battery use, keep one fixed 2.4 GHz AP channel, disable home-network
scanning while the AP is active, avoid five-second user-space polling except in
the modem firmware helper, and only start the modem/rmtfs stack when the AP is
needed. Do not enable Wi-Fi powersave on the AP interface unless a measured
client test proves it remains stable; many AP drivers trade beacon reliability
for the small current saving.

## Direct-write review

### Expected, bounded runtime writes

- `krotoa-usb` assigns the USB maintenance address.
- `publish_radio_variant.py` writes the kernel's volatile
  `/sys/bus/platform/devices/mmi-unit-info/radio` attribute after validating the
  handset serial, modem-offline state, and the read-only `hw` partition.
- `krotoa-radio` writes only remoteproc control attributes (`recovery`,
  `firmware`, `state`) and restores the prior values on exit. It hashes the
  four modem calibration block devices before and after the run.
- Console/power helpers write framebuffer, backlight, and reboot-mode sysfs
  controls. These are runtime controls, not UFS partition writes.

### Destructive paths that must remain operator-only

- `tools/flash_krotoa.py` can flash `boot_b` and `userdata` through U-Boot
  fastboot. It has serial/product/slot/unlocked-state/battery checks, but it is
  still a destructive installer and must never be called from a boot service.
- `tools/install_bookworm_rescue.py` streams `dd` directly to resolved
  `userdata` and `boot_b` devices. It has strong PARTUUID, size, hash, and
  read-back checks; keep it out of normal runtime images.
- `seed_modem_storage.py` and `install_modem_factory_files.py` copy modem data
  into private working storage. They correctly require the modem offline and
  read-only source mounts, and they refuse to replace existing destinations.
- `radio_runtime_trial.sh` changes the global firmware search path and starts
  rmtfs/tqftpserv; it is a qualification tool, not a service dependency.

## Key-path remediation applied

The hotspot, rescue, and base-image builders no longer contain the rotated
operator public key. They now fail closed unless the release operator supplies
`KROTOA_SSH_PUBKEY_FILE` explicitly. This prevents a future rebuild from
silently reinstalling the compromised key.

## Recovery sequence

1. Put Krotoa in Motorola fastboot and boot the verified RAM maintenance/rescue
   image. The prepared key-recovery FIT is
   `artifacts/rescue-20261212-ssh-recovery/krotoa-rescue.itb`; it is RAM-only
   and has not been flashed.
2. Confirm serial `ZL8324ZNRK`, mount `userdata` read-only, and verify the
   hostname/PARTUUID before touching `/root/.ssh/authorized_keys`.
3. Install the current workstation public key with mode `0600`, save the old
   key under a root-only backup, unmount, and reboot.
4. Accept the newly observed host key only after the USB serial identity check,
   then verify SSH, NetworkManager, iwd, ModemManager, and the AP profile.

## 12 December live verification

- RAM rescue booted successfully; userdata was mounted only after serial and
  PARTUUID checks.
- The rotated key fingerprint was installed for `root` and `krotoa`; the old
  key was preserved in a root-only timestamped backup. No boot or userdata
  image was flashed.
- Authenticated SSH returned after a warm reboot using the current key.
- `krotoa-modules.service`, `krotoa-radio.service`, `krotoa-hotspot.service`,
  NetworkManager, ModemManager, and SSH are active; no units are failed.
- The AP recovered from a deliberate disconnect in 12 seconds. Final state is
  `wlan0=10.42.0.1/24`, cellular default route on `qmapmux0.0`, and an HTTPS
  request through the cellular route returned status 200.
- The live supervisor and race-safe explicit module loader were installed. The
  source tree contains the same changes for the next image build.

The normal terminal/UI remains on after boot (`schedutil`, Bluetooth and the
backlight are active). For unattended hotspot duty, invoke the existing
`krotoa-black-hotspot hotspot` mode to turn off the display, touch rails,
Bluetooth, and UI while retaining LTE + Wi-Fi AP; it was not made the default
without an explicit kiosk-mode decision.


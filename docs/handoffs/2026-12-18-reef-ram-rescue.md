# Reef RAM rescue: live handoff

Reef serial **ZL8326FWKM**, product **fogona**, is running RAM-only Linux rescue.
Dedicated key login was verified as root. Phone storage has not been mounted or
written. This does not yet repair keys in the installed OS.

Host interface: `enx024b52430002`, `172.16.43.2/24`.
Rescue: **172.16.43.1**, not the normal OS address 172.16.42.1.
USB serial: `/dev/ttyACM0`.

Verified SSH command on heuristic-friction:

```sh
ssh -i ~/.ssh/kangaroo-reef \
  -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile=/home/dylanmccapes/dev/star_learning/kangaroo_park/device_build/power/recovery-20261211/known_hosts \
  root@172.16.43.1
```

This uses the rescue's pinned SSH host key. No private key was copied to the
phone. Rebooting leaves rescue and loses its RAM state.

## What fixed the failed handoff

Host USB/network commands work from this agent's execution environment. The other
agent's inability to open netlink/libusb did not establish a host-wide limitation.

Sending the bare FIT directly to Motorola with `fastboot boot ...itb` did not
boot rescue. The host CLI printed `creating boot image`, wrapped the FIT as an
Android kernel, and Reef returned to Motorola fastboot despite the OKAY response.

Correct route used:

1. Verify hashes against `krotoa/artifacts/maintenance/manifest.json`.
2. From Motorola fastboot, RAM-boot
   `krotoa/artifacts/maintenance/boot-fogona-maintenance.img`.
3. Wait for USB manufacturer U-Boot, VID:PID 18d1:4ee0. U-Boot currently has no
   serial string; the verified physical USB path was `usb:1-2.1.4`.
4. Verify `getvar version-bootloader` reports U-Boot maintenance.
5. `fastboot -s usb:1-2.1.4 stage krotoa/artifacts/reef-key-rescue-current.itb`
   sends the unwrapped FIT into RAM.
6. Send the Fastboot protocol command `boot` without a new download/wrapper.
   The narrowly scoped helper is saved in the evidence directory below. It checks
   physical USB path, manufacturer, VID/PID, Fastboot interface and endpoints.
7. Observe `enx024b52430002`, then verify root SSH and `/proc/mounts`.

Maintenance has automatic disk boot and Fastboot flashing compiled out. No
`flash`, `erase`, slot change, disk mount, or filesystem write was performed.
The old rescue build-ID contains NOT_HARDWARE_TESTED; this is inherited metadata,
not an accurate statement about the now-tested key rescue instance.

## Evidence

Private workstation directory:
`/home/dylanmccapes/dev/device-backups/reef-recovery-20261218/`

- `fastboot-boot.txt`: original direct-FIT attempt (returned to Motorola).
- `maintenance-boot.txt`: successful maintenance RAM boot transfer.
- `boot-staged-rescue.py`: only sends the staged-image boot command; no flashing.
- `rescue-verification.txt`: root identity, USB IP and actual mounts.
- `receipt.json`: verified state and limits.

Current FIT and key fingerprint are recorded in
`krotoa/artifacts/reef-key-rescue-current.itb.json`. Rescue was rebuilt with
`python3 tools/build_reef_key_rescue.py --public-key ~/.ssh/kangaroo-reef.pub`.
No unrelated working-tree changes were committed or overwritten.

## Latest retry

One retry accepted boot but never enumerated Linux USB. After the owner returned
Reef to Motorola fastboot, the next retry succeeded and root SSH was verified
again. Latest protocol helper calls were `--send-only` followed by
`--read-response` in separate invocations, matching the first successful
sequence. The failed attempt's root cause is not established; do not claim this
is a proven USB timing fix. Current state is RAM rescue, storage unmounted.
Leave the device powered on rather than returning it to fastboot again.

# Krotoa — Linux phone and on-demand camera relay

Krotoa is the Moto G Play 2024 (`fogona`, serial `ZL8324ZNRK`) running Debian
Bookworm ARM64 with a device-specific Linux kernel. It provides a local touch
terminal/search interface, cellular connectivity, and brief photo transfers
from Adelaine. It is a separate handset from Reef, the Kangaroo Park kiosk.
Do not interchange their images, partition identities, firmware or SSH keys.

## Current state — 14 December 2026, Pacific

| Component | Verified state and limits |
| --- | --- |
| USB maintenance | SSH at `172.16.43.1`; workstation side `172.16.43.2/24` |
| Cellular | Existing Family Mobile SIM and LTE configuration retained; no carrier changes in the camera work |
| Photo transfer | Final local test fetched and decoded `791.jpg` in 19 seconds, then turned the hotspot and Wi-Fi off |
| Adelaine return | Returned to Breakdown at `10.0.0.241`; capture, Whisplay viewer and Grafo connection remained active |
| Public requests | Public health returns 200; authenticated request stream verified over cellular |
| Remote listener | Enabled and connected; hotspot stays off, no photo request queued |
| Power | Hotspot is off when idle; battery life and long-term reliability remain unmeasured |
| Touch workbench / Godot | See the dated [workbench report](WORKBENCH.md); staging is not proof of installation or handset GPU qualification |

Evidence: [final photo-transfer receipt](evidence/adelaine-on-demand-20261214.json).
Historical installation details and earlier qualifications are preserved in
[bring-up history](BRINGUP_HISTORY.md). They must not override this current
operating policy or be treated as evidence that a newly built image was tested.

## How the pieces fit together

```text
Workstation requester → Cloudflare → workstation nginx → photo inbox
                                                        ↑
                                   outbound HTTPS stream from Krotoa
                                                        ↓
                       existing home SSH path, if reachable
                         OR BLE request + temporary hotspot
                                                        ↓
                       Adelaine → JPEG over SSH → Krotoa
                                                        ↓
                             HTTPS upload → workstation storage
```

Krotoa contacts the workstation through an outbound authenticated HTTPS
connection, so it needs no inbound cellular port. This is not an SMS listener.
The phone tries Adelaine's home address first. Otherwise BLE asks the nearby
Pi to join Krotoa briefly; SSH copies the newest completed still and asks the
Pi to return home. Independent deadlines limit an abandoned visit. Adelaine
continues capturing while offline; the request does not force a new exposure.

- [Photo requests](PHOTO_REQUESTS.md): commands, deadlines, authentication and recovery.
- [Temporary SMS/BLE profile](SMS_BLE.md): exact `hey`/`sup` responder and one BLE peer.
- [Cellular and hotspot](HOTSPOT.md): addresses, manual operation and power policy.
- [Workstation photo service](photo_service/README.md): HTTPS API, DNS, storage and model processing.
- [Adelaine](../fleet/adelaine/README.md): capture, display, keyboard and network control.
- [Gadget connection guide](../gadget/ADELAINE_CONNECTION_HANDOFF.md): local SSH retrieval and BLE control.

## Connect over USB

Run on the workstation, from this repository's root:

```sh
ssh -F /dev/null -i ~/.ssh/id_ed25519 \
  -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile="$PWD/krotoa/config/krotoa-known-hosts-20261212" \
  root@172.16.43.1
```

This uses the current workstation identity and the pinned phone host key.
The `.pub` file is not an SSH private identity. After key rotation, update
an authorized key through an already trusted login or recovery path; do not
bypass host-key checking. USB is a maintenance network with no workstation
default gateway or DNS assigned through it.

The local application user is `dylan`; use that account for ordinary terminal
work and sudo when needed. Passwords are not recorded here. A normal reboot
preserves the filesystem and configuration. Flashing `userdata` replaces it.

## Daily commands

On Krotoa as root (or with sudo):

```sh
# Read-only: these do not start a hotspot.
krotoa-photo-command status
systemctl is-active krotoa-photo-remote.service krotoa-hotspot.service
nmcli radio wifi
journalctl -u krotoa-adelaine.service -n 40 --no-pager
```

To request a photo intentionally, use **one** of these alternatives. Each
command starts a separate retrieval and may briefly activate the hotspot:

```sh
krotoa-photo-command request                 # print metadata after retrieval
# OR:
krotoa-photo-command photo > /tmp/adelaine.jpg
```

Phone files are under `/var/lib/krotoa/adelaine/`: numbered JPEGs, `latest.json`,
`status.json`, and any durable remote-upload state. The radio lease is transient
under `/run/krotoa-adelaine/`. Do not delete an active lease to clear an error;
stop the request service so its cleanup can run.

## Update software without flashing

The working phone can be maintained over SSH. A source edit, package update,
or service change does not require a new kernel or disk image.

Storage retention is now one full-system recovery image per device, plus small
boot/recovery tools and private hardware inputs. See the
[retained-image manifest](config/retained-backups.json) and
[20 December cleanup record](../CLEANUP_REPORT_20261220.md). Historical R4 images
and their full filesystem staging/backups were retired; they are not the
current installation or an ordinary application-update path.

From the workstation repository root:

```sh
python3 krotoa/tools/install_adelaine_on_demand.py
```

This targeted installer requires Krotoa over USB and Adelaine on home Wi-Fi.
It installs the request/return helpers, creates a restricted phone-to-Pi key,
pins the active Pi host key, and disables automatic hotspot preference and
lighttpd. It backs up replaced files and preserves carrier credentials. It
restarts Adelaine's BLE agent, so avoid deploying during a transfer or pairing.
It does not install a new OS or copy operator private keys.

After the public origin is reachable, the separate
`python3 krotoa/tools/enable_photo_remote.py` installs the remote listener,
copies the private API token and enables it. Do not run that merely to inspect
status. See the photo-service README for the readiness check first.

## Builds, firmware and source ownership

| Directory | Purpose |
| --- | --- |
| `tools/` | Builders, targeted installers and validation commands |
| `rootfs/`, `network-rootfs/`, `ui-rootfs/` | Files staged into their respective device layers |
| `config/` | Build configuration, pinned host identity and dated receipts |
| `rescue/` | Recovery build inputs; not ordinary app deployment |
| `evidence/` | Dated observations with their qualification limits |
| `photo_service/` | Workstation backend; does not run on the phone |
| `artifacts/` | Generated outputs, normally ignored by Git |

The builders include the on-demand helpers and leave the persistent hotspot
watcher disabled. No new flash image was built or flashed for this change.
Existing images do not gain changes simply because Git was updated. Before a
rebuild or flash, verify target serial, source revision, artifact hashes and
recovery access. Historical R4/0.0.1 images are not interchangeable with the
current installed filesystem.

NetworkManager owns Krotoa's Wi-Fi through iwd; ModemManager handles cellular
control. Adelaine separately uses DietPi's wpa_supplicant. Device firmware and
kernel-module policy are documented in historical receipts; this camera
change neither replaces them nor changes modem calibration or identity.

## Verification and recovery

The latest work ran six photo-request failure-path tests, eight backend tests,
and one Gadget script test. The final on-device cycle verified a valid
640×480 JPEG and cleanup. Earlier Bluetooth-return and DHCP failures are
recorded in the receipt; one successful final cycle is not an endurance test.

If a request is stuck, on Krotoa:

```sh
systemctl stop krotoa-adelaine.service
systemctl stop krotoa-photo-ap-deadline.service
nmcli connection down krotoa-hotspot
```

On Adelaine, `systemctl stop adelaine-visit.service` invokes its return cleanup;
`adelaine-net connect home` explicitly restores Breakdown. Prefer these paths
over restarting NetworkManager, Bluetooth, or the whole phone blindly.

The public health and authenticated stream now pass; the listener is enabled
over cellular. No SMS-triggered retrieval, public end-to-end photo request, or
battery endurance result is claimed. Hotspot testing remains paused.

## Field recovery: manual hotspot controls

See the [repair record](../docs/audits/2026-12-14-field-recovery.md) for deployed changes, local Makefile commands, backups, verified tests and remaining field checks.

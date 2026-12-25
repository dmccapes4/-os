# Kangaroo Pouch: LTE requests and Adelaine photos over BLE

The replacement source now uses **upstream blessh + OpenSSH** for every camera
operation. See [migration and staging](../blessh/README.md). This change is
staged, not yet deployed to the field devices; older deployment evidence below
describes the previous GATT implementation.

This is the Debian phone at `root@172.16.42.1` over maintenance USB, with the
`kangaroo-reef` operator key. Its hostname is `kangaroo-pouch`; it is distinct
from Krotoa. Routine changes copy inspectable source and restart one service.
No phone image or firmware rebuild is involved.

## Request path

1. An authenticated request enters
   `https://krotoa.dylanmccapes.systems/photos/pouch/requests`.
2. Pouch receives it through an outbound HTTPS stream over its LTE connection.
3. It opens an authenticated SSH connection to Adelaine through blessh over BLE.
   No shared Wi-Fi, IP address, pairing or hotspot is needed.
4. It lists stored IDs, retrieves a chosen/latest JPEG or thumbnail, or requests
   one new capture. Downloads use pinned IDs and SHA-256 verification, with raw
   JPEG stdout through SSH rather than custom BLE chunks.
5. Photos are uploaded to the existing authenticated `POST /photos` inbox.
   The phone verifies the returned checksum, then acknowledges the request.
   Catalog requests return IDs directly without uploading photos.

The remote trigger is an HTTPS request carried over LTE. SMS is not required.
The socket waits with a 30-second heartbeat; BLE is opened only for a request.
The Pouch queue is separate from the older Krotoa hotspot request queue.
`adelaine.dylanmccapes.systems` did not resolve during this deployment, so this
uses the existing verified Krotoa hostname and photo API.

## Local phone commands

The existing root and Kangaroo Makefiles include `commands.mk`; `make help`
shows these alongside the phone, keyboard, Qwen and hotspot tools:

```sh
make photos
make photos BEFORE=285
make photo-thumbnail ID=285
make photo-latest ID=285
make photo-capture
make upload-thumbnail
make upload-capture
make photos-remote
```

`photos`, `photo-latest`, `photo-thumbnail` and `photo-capture` are local BLE
utilities and work without internet access. The upload/remote commands queue
authenticated LTE work and print its request ID. `pouch-adelaine` exposes the
same CLI as Gadget's camera utility. Previews fit within 320×240 and live
separately from full-size JPEGs.

## Requests from the workstation

From the repository root:

```sh
.venv/bin/python fleet/pouch-photos/request.py list
.venv/bin/python fleet/pouch-photos/request.py thumbnail --id 285
.venv/bin/python fleet/pouch-photos/request.py latest
.venv/bin/python fleet/pouch-photos/request.py capture --thumbnail
```

The tool reads the existing private token from
`~/.config/krotoa-photos/token`; it is never embedded in Git or command arguments.
It waits for completion, verifies returned image bytes and saves one JPEG under
`~/Pictures/adelaine/`. Use `--output FILE` or `--no-wait` when needed.
Catalog output includes `ids` and `more`; use its last ID with `--before` for
the next page. Valid operations are fixed, with no remote shell/path/URL input.

## Installation and maintenance

Native prerequisites are NetworkManager, ModemManager, the existing handset
radio/firmware stack, BlueZ and `python3-dbus`. `systemd-timesyncd` is installed
and enabled: the handset was booting into 1970, which invalidates HTTPS
certificates. Deployment bootstraps UTC only if the clock predates 2020; it does
not change the locale or timezone. The saved `reef-cellular` profile has normal
autoconnect enabled; its carrier/APN settings were preserved.

BlueZ's `PreferredBearer` API selects LE for this dual-mode Pi, whose generic
Connect otherwise selects BR/EDR and reports ProfileUnavailable. Initial setup
enables `Experimental=true`, preserving the previous configuration; later
updates leave it alone. Security settings and other Bluetooth peers are not
modified. The client disconnects only a link that it opened.

```sh
.venv/bin/python fleet/pouch-photos/deploy.py
make -C fleet/pouch-photos test PYTHON="$PWD/.venv/bin/python"
```

The deployment checks the phone hostname and uses pinned SSH host identity.
Its explicit source manifest is installed under `/opt/pouch-photos-source`.
The phone does not need SFTP: deployment uses tar over SSH. The private token
is readable only by `kangaroo`; configuration is `/etc/pouch-photos/config.json`.
`pouch-photos.service` runs as that user and stores state in
`/var/lib/pouch-photos`. Backend Python dependencies are in
`krotoa/photo_service/requirements.txt`; the phone needs no pip packages.

## Recovery and qualification

Capture is written once. A restart without a confirmed capture ID reports an
unknown result and never resubmits capture. Once an ID is confirmed, restart can
resume that stored photo. Failed upload attempts reuse the verified local JPEG;
the inbox deduplicates by its checksum. Camera errors return failed requests
instead of silently claiming success. Failed requests require a new intentional
request; no camera timeout causes a repeated shot.

Diagnostics on the phone:

```sh
systemctl status pouch-photos
journalctl -u pouch-photos -n 50
mmcli -m any
ip route get 1.1.1.1
timedatectl show -p NTPSynchronized
```

Verified: Verizon LTE registration and an IPv4 bearer, internet package download
over the cellular route, synchronized time, and authenticated request delivery/
acknowledgement over LTE. Pouch retrieved image 285's 4,897-byte, 320×180 preview
over BLE, recovering interrupted reads, then uploaded those exact bytes over
LTE to the photo inbox. Uploaded SHA-256:
`3d1c810ccb4901cad9494436c65f01cc235a0c9673a51066327295a446e8fb31`.
The successful BLE diagnostic temporarily paused Adelaine Wi-Fi with an
automatically verified restoration timer; SSH returned afterward. A subsequent
complete automatic request→LTE listener→BLE thumbnail→upload→acknowledgement
passed in **11.6 seconds**, request `aab8fdbbdf0a1d7b633187b172794592`, returning
the same photo checksum above. The capture and network configuration was not
replaced. Radio endurance, full-size relay, live browsing and capture with the
replacement camera still need the [additional tests](TESTING.md).

Host tests cover upload retry without another capture, unknown-capture recovery,
catalog requests, checksum failure and queue separation. `pouch-photos.service`
is enabled and running on the phone. Do not infer successful new capture from
the stored-thumbnail test; the earlier USB-camera frame timeout is documented
in Adelaine's BLE README.

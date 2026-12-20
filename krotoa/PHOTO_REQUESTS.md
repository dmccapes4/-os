# On-demand Adelaine photos

Current work: 14 December 2026. This replaces the always-on hotspot policy for
camera retrieval. The cellular connection stays available; Wi-Fi is leased
only when a photo cannot be fetched over the existing home network.

## Request sequence

1. An authenticated request arrives at `https://krotoa.dylanmccapes.systems/photos/requests`.
2. Krotoa receives it over an outbound HTTPS stream. No inbound cellular port
   or SMS command is required. The origin is heuristic-friction.
3. Krotoa tries Adelaine's home SSH address, `10.0.0.241`.
4. If unavailable, Krotoa opens a BLE connection, starts its temporary AP,
   and tells Adelaine to visit it. Adelaine applies its reserved address
   `10.42.0.199/24` directly; no DHCP negotiation is needed for the short visit.
5. Krotoa copies the newest completed JPEG over SSH and checks its length,
   SHA-256 and JPEG boundaries before publishing it to local storage.
6. A restricted SSH command asks Adelaine to return to its previous home/offline
   state. BLE is the fallback if SSH failed. Krotoa restores its
   previous Wi-Fi state and uploads the photo over its internet connection.

This retrieves the newest completed capture; it does not force the camera to
take a new picture. Adelaine now captures once per second by default (configurable). Photos remain in
`/var/lib/krotoa/adelaine/`, with `latest.json` and `status.json`.

## Power and failure bounds

- `krotoa-hotspot.service` and Adelaine's preference timer are disabled.
  The saved hotspot profile does not autoconnect.
- The phone's AP deadline is 150 seconds. The Pi's visit expires after 180
  seconds even if Krotoa disappears. Cleanup also runs after a failed request.
- A manually active hotspot is not taken over by photo requests.
- The remote stream sends a blank heartbeat every 30 seconds to fit the
  existing nginx timeout. Actual cellular battery cost has not been measured.
- Repeated requests coalesce while one is pending. Interrupted requests are
  not replayed automatically. Upload retries reuse the downloaded photo.
- `lighttpd` is disabled on Adelaine. Gadget also retrieves over SSH.

## Local operation

On Krotoa (root, or prefix with sudo), status and journal checks do not start
the hotspot:

```sh
krotoa-photo-command status
journalctl -u krotoa-adelaine.service -n 40
```

When intentionally retrieving, choose one of these alternatives. Each starts
a separate request and can activate the hotspot:

```sh
krotoa-photo-command request    # retrieve and print metadata
# OR:
krotoa-photo-command photo > /tmp/adelaine.jpg
```

Workstation deployment, from the repository root (not status checks):

```sh
python3 krotoa/tools/install_adelaine_on_demand.py
# Only after public connectivity is ready:
python3 krotoa/tools/enable_photo_remote.py
# Only for an intentional remote photo request, not a readiness probe:
python3 krotoa/tools/request_adelaine.py
```

The first installer uses USB SSH to Krotoa and home SSH to Adelaine. It creates
a dedicated photo-only key on Krotoa, pins Adelaine's active Dropbear host key,
and adds a forced-command authorization on the Pi. Operator private keys are
never copied. Existing files are backed up under
`/var/backups/adelaine-on-demand/`; Wi-Fi has a separate
`wpa_supplicant.conf.pre-photo-requests` backup. Secrets stay outside Git.

The remote installer copies the workstation's existing private API token into
`/etc/krotoa/photo-keys/remote-token`. It enables `krotoa-photo-remote.service`.
The workstation backend is the user service `krotoa-photos.service` on
`127.0.0.1:8786`, behind the existing nginx `/photos` proxy. Uploaded photos
use the existing KrotoaCam storage and metadata pipeline.

## Remote endpoint status

For DNS, VPN routing, API authentication and workstation storage details, use
the [photo-service README](photo_service/README.md). It also provides a public
health check that does not create a request or turn on the hotspot.

The final local revision completed a 19-second request, retrieved `791.jpg`,
returned Adelaine to Breakdown, and left Krotoa Wi-Fi and all hotspot/request
services inactive. Capture, display, BLE and the Grafo connection remained
active on Adelaine. Earlier tests exposed Bluetooth return and DHCP failures;
return now uses SSH and the Pi uses its reserved address directly. This is a
successful short test, not an endurance or battery-life qualification. Further
hotspot testing was stopped at the operator's request.

Public readiness now passes: `/photos/health` returns 200 and Krotoa's
`krotoa-photo-remote.service` is enabled, active and authenticated to the
outbound request stream over cellular. The operator corrected the origin to
`67.181.34.185`, restored forwarding, and disabled Proton VPN. Both request
stores were empty before activation. No photograph was requested; the hotspot
and `krotoa-adelaine.service` remain inactive.

See [public stream evidence](evidence/public-stream-ready-20261214.json).
Earlier 522 results remain in dated receipts. No public end-to-end photo
retrieval, SMS trigger or battery endurance test has passed yet. Starting
`request_adelaine.py` is an intentional retrieval and may activate the hotspot;
do not use it as a health check while radio testing is paused.

## Manual recovery

```sh
# Krotoa: stop a request and its temporary AP
systemctl stop krotoa-adelaine.service
systemctl stop krotoa-photo-ap-deadline.service
nmcli connection down krotoa-hotspot

# Adelaine: restore the configured home network
systemctl stop adelaine-visit.service
adelaine-net connect home
```

The BLE control service is the existing local fleet interface. The visit token
correlates requests; it is not an authentication secret. SSH protects image
transfer, and HTTPS requests require the private bearer token. Do not expose
the BLE control protocol as an unauthenticated internet command interface.

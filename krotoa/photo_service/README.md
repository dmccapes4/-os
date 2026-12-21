# Krotoa photo inbox and remote-request service

This backend runs on **heuristic-friction**, not on Krotoa or Adelaine. It
accepts authenticated photo uploads, stores the original bytes, and asks local
Ollama for a descriptive filename and metadata. It also holds requests for
Krotoa to retrieve one Adelaine photo.

## Current status — 14 December 2026, Pacific

Public `/photos/health` now returns **200**, and Krotoa has authenticated to
`/photos/requests/wait` over its cellular connection. The remote listener is
enabled and active. Both request stores were empty before enabling it; the
hotspot and retrieval service remain inactive. No photo request was created.
See the [stream readiness receipt](../evidence/public-stream-ready-20261214.json).

The operator restored port forwarding, disabled Proton VPN, and corrected the
Cloudflare origin to the home public IPv4 `67.181.34.185`. Earlier 522 checks
are preserved in the dated evidence files. Public end-to-end photo retrieval
and cellular battery endurance remain unqualified; further hotspot testing
is still paused at the operator's request.

## Network path and DNS

```text
Internet HTTPS :443
  → Cloudflare proxy for krotoa.dylanmccapes.systems
  → Xfinity WAN IPv4, TCP 443 forwarded to 10.0.0.82
  → workstation nginx :443, matching server_name
  → http://127.0.0.1:8786/photos...
```

The backend binds only to loopback. nginx uses the existing Cloudflare Origin
certificate at `/etc/ssl/cloudflare/origin.pem` and private key alongside it.
Cloudflare handles the public edge certificate. These are different TLS links;
an edge renewal does not fix an unreachable origin.

The operator reported that `@` was accidentally changed to `185.98.169.63`.
A direct workstation check established that address as the current Proton VPN
exit, not the gateway address to use with home port forwarding. Restore the
origin to the Xfinity WAN IPv4. If `krotoa` is a CNAME to the apex, it follows
`@`; if it has its own A record, correct that record separately. Review any
origin AAAA record too rather than assuming IPv4 is the only published route.

With proxying enabled, public DNS lookups show Cloudflare's addresses. Green
DNSChecker results show resolution, not connectivity to this workstation.
Check the exact `krotoa.dylanmccapes.systems` hostname and then the HTTPS service.

The workstation also had Proton active: a route lookup for traffic sourced
from `10.0.0.82:443` selected `proton0`. If DNS is correct and 522 persists,
inspect reply routing and firewall policy before repeatedly changing
certificates. No VPN exception, VPN disconnect, firewall change or router
change was performed by the camera deployment.

## Readiness checks — no photo or hotspot activation

On the workstation:

```sh
systemctl --user status krotoa-photos.service
journalctl --user -u krotoa-photos.service -n 40 --no-pager
curl --max-time 15 http://127.0.0.1:8786/photos/health
curl --max-time 30 https://krotoa.dylanmccapes.systems/photos/health
```

`/photos/health` is intentionally unauthenticated and returns service/model
names. A 200 verifies that HTTP path, not SIM connectivity, model availability,
BLE reachability or a photo transfer. Other photo routes require a token.
A 401 from a protected route without a token is expected. A 522 is the public
origin connection failure observed during bring-up; a 502 instead suggests
checking nginx's local upstream. Do not disable TLS verification to hide an
origin-routing issue.

## Services and configuration

| Setting / file | Meaning |
| --- | --- |
| `krotoa-photos.service` | Workstation **user** service; template in this directory |
| `server.py` | Loopback HTTP server and one local vision worker |
| `requests_queue.py` | Durable single-photo request queue |
| `KROTOA_PHOTO_ROOT` | Optional storage override; default `~/dev/images/krotoa_cam` |
| `KROTOA_PHOTO_TOKEN` | Optional token-file override; default `~/.config/krotoa-photos/token` |
| `KROTOA_PHOTO_PORT` | Optional loopback port; default `8786` |
| Ollama | Default `http://127.0.0.1:11434`, model `llama3.2-vision:latest` |
| `nginx-krotoa.conf` | HTTPS virtual host and `/photos` proxy |
| `deploy-web.sh` | Operator-run privileged nginx install/validation/reload |

Runtime dependencies are Python 3 and Pillow, plus nginx for the public route
and Ollama/model for descriptions. Pillow was already installed. No package
installation or dependency changes are required by this documentation update.
The phone request client uses Python's standard library and existing system
commands; Ollama does not run on the phone.

## Uploads, storage and model processing

Every upload is decoded/validated before acceptance: JPEG or PNG, at most
16 MiB and 40 million pixels. The store retains a 1 GiB free-space reserve.
The SHA-256 of the original bytes is the photo id and deduplicates retries.

Under the configured storage root:

| Path | Purpose |
| --- | --- |
| `.pending/` | Original accepted images awaiting description/final naming |
| `.jobs/PHOTO_ID.json` | Durable upload/model state |
| `.requests/REQUEST_ID.json` | Durable remote retrieval request state |
| `krotoa_cam.jsonl` | Received/completed metadata events |
| `YYYY-MM-DD_title_HASH.jpg` or `.png` | Original photo bytes after final naming |
| `.service.lock` | Prevents two backend processes sharing the same store |

Vision runs after the image is safely stored. It receives a resized copy,
returns title/caption/tags, and the server sanitizes the filename. The original
file is not recompressed for storage. If Ollama is unavailable, the image stays
pending and description is retried after 60 seconds. A completed remote
retrieval therefore does not mean model description has finished.

KrotoaCam and Adelaine uploads share this inbox. The current upload API does
not carry a separate Adelaine device identity; job metadata uses the generic
`source: krotoa`. There is no automatic photo/request retention policy here.
Monitor storage and archive deliberately; do not assume the earlier video
rotation rules apply to this directory.

## API

Kangaroo Pouch uses a separate typed queue at `/photos/pouch/requests` with
`latest`, `thumbnail`, `capture`, and `list` actions. Its `/wait`, `/ID` and
`/ID/result` routes mirror the older request API; list results contain a
`catalog` object instead of a photo ID. Original Krotoa requests are unchanged.
Uploads identify their sender through the validated `X-Fleet-Source` header.
See [the LTE/BLE relay runbook](../../fleet/pouch-photos/README.md).

All routes below require `Authorization: Bearer TOKEN`, except health. The
private token must not appear in Git, examples, screenshots or command history.
Use the supplied tools, which read the token from its private file.

| Method / route | Result |
| --- | --- |
| `GET /photos/health` | Unauthenticated backend identity |
| `POST /photos` | Raw JPEG/PNG bytes with Content-Length; returns upload job, 202 while queued or 200 if already complete |
| `GET /photos/PHOTO_ID` | Upload/model job metadata; photo id is 64 hex characters |
| `GET /photos/PHOTO_ID/image` | Original image bytes, including while model work is pending |
| `POST /photos/requests` | JSON object (normally `{}`); enqueue/coalesce one fixed `photo` action, 202 |
| `GET /photos/requests/REQUEST_ID` | Retrieval state; request id is 32 hex characters |
| `GET /photos/requests/wait` | Phone's newline-delimited JSON stream; one listener, blank heartbeat every 30 seconds |
| `POST /photos/requests/REQUEST_ID/result` | Phone acknowledgement: `complete` + `photo_id`, or `failed` + error |

The service accepts a fixed photo action, not arbitrary remote shell commands.
Requests coalesce while one is pending/running. Pending requests expire after
10 minutes; dispatch gives a running request a new 10-minute deadline. Expiry
is evaluated when state is read or claimed. Delivery is at most once: an
interrupted accepted job is reported failed rather than automatically waking
the hotspot again. A failed request needs an intentional new request.

The phone persists its upload state. Failed uploads retry the same saved photo,
not another camera visit. The stream blocks on a socket; it is not polling
Wi-Fi, but its cellular battery cost has not been measured.

## Deployment and intentional use

The user unit uses `%h/dev/kyrios-os/krotoa/photo_service/server.py`. If the
checkout moves, update the unit's ExecStart. Git pull updates source; restart
this user service to load changed Python code. Full OS installation is not
required. A missing token is a startup error; preserve the existing token and
permissions. Rotating it requires updating both workstation and phone copies.

For an initial unit installation, after dependencies and the private token
are present, run as the workstation user from the repository root:

```sh
install -D -m 644 krotoa/photo_service/krotoa-photos.service \
  ~/.config/systemd/user/krotoa-photos.service
systemctl --user daemon-reload
systemctl --user enable --now krotoa-photos.service
```

The nginx route installer is a separate operator action:

```sh
sudo bash krotoa/photo_service/deploy-web.sh
```

It backs up the existing site, tests nginx and reloads it; it does not edit
Cloudflare DNS, router forwarding or VPN routing. Do not rerun it for every
backend source edit. User-service availability after logout/reboot also depends
on the host's user-session/linger configuration; that was not newly qualified.

Only after public readiness is verified, install/enable the phone listener:

```sh
python3 krotoa/tools/enable_photo_remote.py
```

This copies the existing token privately to Krotoa, installs the client, and
starts it. A pending unexpired request may be delivered immediately. Review
pending jobs before enabling it when radio tests are paused.

To make **one intentional remote request** later:

```sh
python3 krotoa/tools/request_adelaine.py
```

This can activate the hotspot. It waits for the result, verifies the downloaded
image hash, and saves it under `~/dev/images/adelaine_remote/`. `--no-wait` still
creates a request; it is not a status-only flag. Stop the phone listener with
`systemctl disable --now krotoa-photo-remote.service` on Krotoa when it should
remain idle. Stopping this listener alone does not cancel an already-running
photo service; use the [photo recovery procedure](../PHOTO_REQUESTS.md).

## Development checks

From the repository root, in an environment with Pillow already available:

```sh
python3 -m unittest discover -s krotoa/photo_service/tests -v
python3 -m unittest discover -s krotoa/tools/tests -p test_adelaine_request.py
```

Tests use temporary stores and local HTTP servers. They do not request the
live hotspot. Preserve the dated [device evidence](../evidence/adelaine-on-demand-20261214.json)
when updating source; write a new receipt for a new hardware qualification.

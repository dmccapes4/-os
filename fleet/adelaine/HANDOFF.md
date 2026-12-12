# Handoff — Adelaine media → Krotoa hotspot provider / interface

## Done (this branch of work)

Adelaine (Pi Zero 2 W, DietPi) captures and serves stills on the **home LAN**:

| Item | State |
| --- | --- |
| Camera | Logitech C270 on `/dev/video0` (`uvcvideo`) |
| Capture | `adelaine-capture.timer` → one MJPEG still / minute via `ffmpeg` stream-copy |
| IDs | Linear files `/var/lib/adelaine/images/{n}.jpg`, `next_id` / `latest_id` |
| HTTP | `lighttpd` CGI: `GET /media/latest`, `GET /media?img_id={n}` |
| LED | `/etc/adelaine.conf` `camera_led=off\|on` + `adelaine-led` (`uvcdynctrl` LED1 Mode) |
| SSH (home) | `ssh -i ~/.ssh/id_adelaine root@10.0.0.241` |
| Deploy | `fleet/adelaine/deploy.sh` (tar-over-ssh; DietPi has no sftp-server) |

Verified live: timer + lighttpd active, ids advancing, both endpoints `200`, LED Mode `0` when off.

Repo artifacts: `fleet/adelaine/` (`bin/`, `systemd/`, `lighttpd/`, `etc/adelaine.conf`, `deploy.sh`, `README.md`).

**Not done yet:** retrieval optimization (indexes, range requests, pruning, thumbnails), and **any** media access path over the Krotoa hotspot.

## Hotspot provider / interface — current ground truth

Krotoa already *is* the cellular hotspot provider. Docs and tooling live under `krotoa/`:

| Piece | Role |
| --- | --- |
| `krotoa/HOTSPOT.md` | Ops: SSID `Krotoa`, gateway `10.42.0.1/24`, Adelaine reserved `10.42.0.199`, recovery |
| `network-rootfs/.../20-adelaine.conf` | DHCP reservation `d8:3a:dd:73:bc:22` → `10.42.0.199` |
| `krotoa-hotspot.service` + watch | Keep NM AP up (iwd will not autoconnect AP) |
| `tools/connect_adelaine_hotspot.py` | Push `wpa_supplicant` Krotoa block (`priority=20`) + `krotoa-prefer-hotspot.timer` |
| `tools/verify_hotspot.py` | Non-mutating HTTPS/SSH qualification |
| `tools/flash_krotoa.py --no-adelaine` | Optional skip of Pi handoff after flash |

Adelaine preference timer roams to `Krotoa` when in range and falls back to home Wi-Fi (`Twinkle`) when not. Media stack today assumes home IP `10.0.0.241`.

## Gaps to close for “hotspot provider/interface”

1. **Address / SSH inventory drift**  
   `connect_adelaine_hotspot.py` still targets home `root@10.0.0.248` and hotspot jump `10.42.0.199`. Live home address is **`10.0.0.241`** with key `~/.ssh/id_adelaine`. Align scripts, HostKeyAlias, and any known_hosts aliases before relying on auto-handoff.

2. **Provider interface (Krotoa side)** — make the phone a stable *service* surface for Adelaine, not only an AP:
   - Stable discovery: reserved DHCP + optional mDNS/`adelaine.local` or a tiny status URL on `10.42.0.1`.
   - Explicit “hotspot ready” signal (LTE up + `krotoa-hotspot` connected) reusable by Pi tools without scraping `nmcli`/`mmcli` ad hoc.
   - Metered-path policy: keep media pulls small; document caps / backoff for clients on cellular.

3. **Consumer interface (Adelaine side)** — how the Pi (and workstation) talk to media when on hotspot:
   - Serve the same `/media/*` on `10.42.0.199` (already bound `*:80`; confirm firewall / lighttpd listen).
   - Client base URL switching: home `http://10.0.0.241` vs hotspot `http://10.42.0.199` (jump via `172.16.43.1` when on USB).
   - Optional: reverse path — Krotoa proxies or caches latest frame so USB-only clients hit the phone, not the Pi.

4. **Bring-up sequence** to re-qualify end-to-end:
   - Krotoa: LTE + AP (`verify_hotspot.py` / HOTSPOT.md).
   - Adelaine: associate, get `10.42.0.199`, `curl` `/media/latest` over hotspot (and via USB ProxyCommand).
   - Confirm `camera_led` and capture timer still behave on battery while associated to Krotoa.

5. **Deferred product work** (after path works): retrieval optimization (manifest of ids, `If-None-Match` / immutable id URLs, SD retention policy), and any UI that picks home vs hotspot provider.

## Suggested next implementation slice

1. Patch `connect_adelaine_hotspot.py` (+ `verify_hotspot.py`) for `10.0.0.241` + `id_adelaine`.
2. Add a thin **provider status** helper on Krotoa (CLI or `GET` on gateway) returning `{ap, lte, adelaine_lease}`.
3. Smoke script: from workstation → USB → Krotoa → `http://10.42.0.199/media/latest`.
4. Only then design caching/proxy or richer “interface” API.

## Quick commands

```sh
# Home LAN media
curl -sI http://10.0.0.241/media/latest
ssh -i ~/.ssh/id_adelaine root@10.0.0.241 adelaine-led off

# Redeploy Pi media stack
./fleet/adelaine/deploy.sh

# Existing hotspot qualification (update IPs/keys first)
python3 krotoa/tools/verify_hotspot.py
```

## Safety notes

- Never commit Krotoa hotspot PSK or `/var/lib/krotoa/hotspot/pi-network.conf`.
- Cellular path is metered; prefer HEAD/`img_id` fetches over bulk sync until retention exists.
- `uvcdynctrl` import warns on kernel 6.x; LED set/get still works — keep stderr silenced in `adelaine-led`.

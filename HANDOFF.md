# Session handoff — Adelaine + Gadget (2026-12-12)

Repo: `/home/dylan/dev/-os`. Operator: Dylan. Next agent: finish **deploying** the cleaned tree onto the devices. Do **not** invent policy, mask DietPi units, rewrite getty/autologin, or obsess over Krotoa/Twinkle.

## Goal

1. Adelaine boots → Breakdown + static **`10.0.0.241/24`**, BLE up, lighttpd up.
2. Camera: when `/dev/video0` exists → **1 Hz** MJPEG capture (`adelaine-camera.path`).
3. Gadget: handheld stack upgraded; bleak installed; BT on; leave NM Wi-Fi alone.
4. From Gadget: Script Deck / Adelaine Radio can talk HTTP (prefer IPv4) or BLE.

## What is wrong on the live devices (why work stalled)

| Symptom | Cause |
| --- | --- |
| Assoc to Breakdown but no IPv4 (`ip=` empty); clients “fall to IPv6” | `ifup` + `wpa-conf` race while `adelaine-net` owns `wpa_supplicant`. Fix: after COMPLETED, `ip addr replace` from `/etc/network/interfaces.d/wlan0.conf` (already DietPi static `10.0.0.241/24`). IPv6 is already disabled on Adelaine via `dietpi-disable_ipv6.conf`. |
| BLE client failed on Gadget | Missing `python3-bleak` (now in `install-handheld.sh`). |
| SD apply never landed | USB reader **write-protect** (`/sys/block/sda/ro == 1`). Flip the physical lock, then copy files or run deploy. |
| Prior agent noise | Masking `dietpi-wifi-monitor`, rewriting getty, Twinkle/Breakdown NM priority scripts, heredoc openbox XML, Krotoa demote theater. **Do not resurrect that.** |

Live check at handoff time: `http://10.0.0.241/media/latest` returned **403** (host up; may need deploy/auth). Gadget SSH may need `~/.ssh/id_ed25519_gadget` / Host `gadget` → `10.0.0.159`.

## Code that is ready (in git tree — may not be on Pi yet)

### Adelaine — `fleet/adelaine/`

| Piece | Role |
| --- | --- |
| `bin/adelaine-net` | `connect home\|hotspot \| disconnect \| status \| scan`. Home = Breakdown; then **`apply_ipv4`** from DietPi static stanza. No conf rewrite, no unit masking. |
| `bin/adelaine-boot` | rfkill + BT/BLE + `connect home` + lighttpd. Camera **not** here. |
| `systemd/adelaine-boot.service` | Runs `adelaine-boot` at multi-user. |
| `systemd/adelaine-ble.service` | GATT agent (`adelaine-ble-agent`). |
| `systemd/adelaine-camera.path` + `adelaine-camera.service` | `PathExists=/dev/video0` → LED + start 1s capture timer. |
| `systemd/adelaine-capture.timer` | `OnUnitActiveSec=1s`, `Persistent=false`. |
| `deploy.sh` | tar-over-ssh to `root@10.0.0.241` with `$HOME/.ssh/id_adelaine`. Enables boot/ble/camera.path/led-boot/lighttpd. |

User set **autologin** themselves — leave getty alone.

### Gadget — `gadget/handheld/`

| Piece | Role |
| --- | --- |
| `upgrade-gadget.sh` | rsync → `sudo install-handheld.sh dylan`. Verify: files, `import bleak`, bluetooth enabled. No NM SSID grepping. |
| `install-handheld.sh` | Installs pad/menu/scripts; `python3-bleak`; `gpi-bluetooth-boot.service`. **Does not** rewrite Wi-Fi profiles. |
| `openbox/rc.xml` | Installed via `install -m …` (not a shell heredoc). |
| Scripts | Face buttons A/B/X/Y → Adelaine setup/retrieve/monitor/recover; Radio via Script Deck Start / System menu. Prefer `curl -4` / IPv4-only HTTP helpers. |

SSH: `Host gadget` → `10.0.0.159`, key `~/.ssh/id_ed25519_gadget`.

## What you should do

### A. Adelaine

Prefer network if `10.0.0.241` answers SSH:

```sh
./fleet/adelaine/deploy.sh
curl -4 -sI http://10.0.0.241/media/latest
```

If only SD/USB:

1. Unlock **write-protect** on the reader (`cat /sys/block/sda/ro` must be `0`).
2. Mount rootfs RW; hostname must be `adelaine`.
3. Install bins + units from `fleet/adelaine/` into `/usr/local/sbin` and `/etc/systemd/system`; enable `adelaine-boot.service`, `adelaine-ble.service`, `adelaine-camera.path`, `adelaine-led-boot.service`.
4. Do **not** mask `dietpi-wifi-monitor` by replacing the unit with `/dev/null`. Do **not** touch getty.
5. Unmount, reseat, boot. Confirm: `ip -4 addr show wlan0` shows `10.0.0.241`, BLE name `adelaine`, capture when camera present.

### B. Gadget

```sh
./gadget/handheld/upgrade-gadget.sh
# or: ssh gadget 'sudo bash ~/gpi/handheld/install-handheld.sh dylan'
```

Confirm bleak + Adelaine BLE/HTTP path from Script Deck.

## Hard rules (operator feedback)

- Simple. Fail loudly (`set -e`). No `|| true` soup that hides breakage.
- Connection to Breakdown is **explicit** (`adelaine-net connect home`). Don’t add demote-hotspot / Krotoa guards into boot.
- Don’t rewrite DietPi `wlan0.conf` address.
- Don’t fight the user’s autologin or NM Wi-Fi choices on Gadget.
- Prefer real files over heredocs for config (openbox already fixed).

## Quick references

```text
Adelaine static:  10.0.0.241/24  gw 10.0.0.1   (interfaces.d/wlan0.conf)
Gadget Wi-Fi:     10.0.0.159
Adelaine BLE:     LocalName adelaine · UUIDs a1e10001/002/003-ade1-…
Media:            GET /media/latest
Control:          GET /control?cmd=…  (never probe status via CGI from itself)
```

Older notes (partially stale on ownership wording): `fleet/adelaine/HANDOFF.md`, `gadget/ADELAINE_CONNECTION_HANDOFF.md`. This file wins for the current deploy task.

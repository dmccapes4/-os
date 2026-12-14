# Adelaine (Pi Zero 2 W)

Still capture + `lighttpd` media. **Gadget owns control** (Wi-Fi, setup, recovery) via Terminal quick commands / BLE.

Adelaine uses **ffmpeg** to grab one native UVC MJPEG frame at a time, then
re-encodes that single frame as a standards-compliant `.jpg`. JPEG is
deliberate: it is the smallest compatible representation for `/media/latest`;
ffplay/mpv on Gadget can show it directly. No MP4/MKV container is needed for
still retrieval. The capture timer deliberately waits one minute between
opens so the Pi Zero camera and USB bus are not kept at video rate.

See [`../../gadget/ADELAINE_CONNECTION_HANDOFF.md`](../../gadget/ADELAINE_CONNECTION_HANDOFF.md).

## Gadget quick commands

| Button | Command | Purpose |
| --- | --- | --- |
| **A** | `setup` | Connect `Breakdown`, start capture/server, confirm `/media` |
| **B** | `retrieve` | Show `/media/latest` |
| **X** | `monitor` | Status (BLE if offline) |
| **Y** | `recover` | Reconnect + restart stack + LED off |

**Adelaine Radio:** System menu → Adelaine Radio, or Terminal Flag → Script Deck → **Start** (A/B/X/Y keys). L/R stay scroll.

```sh
/scripts/adelaine.sh setup|monitor|retrieve|recover|radio|disconnect|led
```

## Endpoints (when on Wi-Fi)

- `GET /media/latest` · `GET /media?img_id={n}`
- `GET /control?cmd=start|status|led-*|connect-home|disconnect|…`

## Policy

- Home SSID: `Breakdown` (fixed intent `10.0.0.241` when reserved/static)
- `Krotoa`: explicit only — never boot default (`disabled=1`, prefer-timer masked)
- Offline path: BLE GATT agent `adelaine`

## Deploy

```sh
./fleet/adelaine/deploy.sh          # when reachable
./fleet/adelaine/pack_offline.sh    # SD/console install
```

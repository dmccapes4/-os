# Adelaine (Pi Zero 2 W)

Battery-conscious still capture on DietPi: one Logitech C270 frame per minute via `ffmpeg`, linear image ids on the SD card, served by `lighttpd`.

## Endpoints

- `GET /media/latest` — newest JPEG
- `GET /media?img_id={n}` — JPEG for linear id `n` (1, 2, 3, …)

## Webcam LED

Config file on the Pi: `/etc/adelaine.conf`

```sh
# flip off (default) / on, then apply immediately
ssh -i ~/.ssh/id_adelaine root@10.0.0.241 adelaine-led off
ssh -i ~/.ssh/id_adelaine root@10.0.0.241 adelaine-led on

# or edit the file and apply
#   camera_led=off
ssh -i ~/.ssh/id_adelaine root@10.0.0.241 'adelaine-led'
```

Capture applies the LED setting before each frame, so a config edit alone is enough by the next minute tick.

## Layout on device

| Path | Role |
| --- | --- |
| `/etc/adelaine.conf` | Runtime config (`camera_led=off\|on`) |
| `/usr/local/sbin/adelaine-capture` | Capture oneshot |
| `/usr/local/sbin/adelaine-led` | Apply LED from config |
| `/usr/local/libexec/adelaine/media.cgi` | lighttpd CGI |
| `/var/lib/adelaine/images/{id}.jpg` | Stored stills |
| `/var/lib/adelaine/next_id` | Next linear id |
| `/var/lib/adelaine/latest_id` | Newest id |
| `adelaine-capture.timer` | Every 1 minute |

## Deploy

From this repo (uses `~/.ssh/id_adelaine`):

```sh
./fleet/adelaine/deploy.sh
```

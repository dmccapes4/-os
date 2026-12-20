# Herrij image gateway (port 8333)

Stores normalized JPEGs on the USB labeled `backup` at `/mnt/backup/images`.

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/image` | Raw image/video frame bytes in body → `ffmpeg` → `000000000001.jpg`, … |
| `GET` | `/image?numago=0` | JSON metadata (`numago=0` is newest; `1` is one before, etc.) |
| `GET` | `/view?numago=0` | JPEG bytes for that slot |
| `POST` | `/meta` | JSON event log → `meta.jsonl` on the USB (`event`, `source`, optional fields) |
| `GET` | `/health` | Liveness JSON (no auth) |

Optional auth: when `/home/dylan/.config/herrij-image/token` exists, send `Authorization: Bearer <token>` on `/image` and `/view`.

Deploy from the workstation:

```bash
/home/dylanmccapes/dev/kyrios-os/herrij/image_gateway/tools/deploy_to_herrij.sh
```

Each stored JPEG is scaled to the SPI panel (**480×320** on `/dev/fb0`) after upload. With an empty inbox, **`μαθθαῖον.png`** is shown (`/usr/local/lib/herrij-image/boot.png`, `herrij-boot-display.service` at boot).

```bash
kyrios-os/herrij/image_gateway/tools/deploy_boot_image.sh
```

LAN endpoint (`10.0.0.196:8333`):

```bash
TOKEN=$(ssh dylan@herrij.local cat ~/.config/herrij-image/token)
curl -sS -H "Authorization: Bearer $TOKEN" \
  --data-binary @photo.jpg -X POST \
  "http://10.0.0.196:8333/image"
curl -sS -H "Authorization: Bearer $TOKEN" \
  "http://10.0.0.196:8333/view?numago=0" -o latest.jpg
```
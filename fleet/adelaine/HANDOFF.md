# Handoff — Adelaine

| Item | Detail |
| --- | --- |
| Host / IPv4 | `adelaine` · DietPi static **`10.0.0.241/24`** on Breakdown |
| Capture | `adelaine-camera.path` → 1 Hz stills while `/dev/video0` exists |
| HTTP | `/media/latest`, `/control?cmd=…` |
| BLE | `adelaine-ble.service` · name `adelaine` |
| Boot | `adelaine-boot.service` → BT/BLE + `adelaine-net connect home` + lighttpd |
| SPI display | OSOYOO 3.5in ILI9488 via `/dev/fb1` (installed explicitly) |
| Keyboard | Grafo BLE keyboard, paired with `adelaine-grafo-pair` |

## Commands

```sh
adelaine-net connect home|hotspot | disconnect | status | scan
./fleet/adelaine/deploy.sh          # when reachable at 10.0.0.241
```

`adelaine-net connect home` associates Breakdown, then applies the static address from `/etc/network/interfaces.d/wlan0.conf` with `ip addr` (avoids ifup/`wpa-conf` leaving the link up with no IPv4).

## OSOYOO display and Grafo

The OSOYOO board is a 480×320 SPI panel. Its vendor overlay is not part of
the normal media deploy because it changes the Pi firmware display pipeline.
After the board is fitted, run as root on Adelaine:

```sh
/usr/local/sbin/adelaine-display-install
systemctl enable --now adelaine-display.service
```

The display service renders the newest JPEG with ffmpeg directly to `/dev/fb1`
and overlays time, Wi-Fi SSID, IPv4 address, BLE state, and image id. It polls
every five seconds. `Ctrl+C` leaves the viewer and opens a shell on tty1; use
`exit` to return to the viewer only after restarting the service.

Put Grafo into pairing mode, scan, then pair the address shown for the
keyboard:

```sh
bluetoothctl scan on
/usr/local/sbin/adelaine-grafo-pair XX:XX:XX:XX:XX:XX
systemctl enable --now adelaine-grafo.service
```

The script stores only the keyboard address in `/etc/adelaine/grafo.conf`.

### Power safety

Do not connect two independent 5V supplies in parallel. The display consumes
5V and shares SPI/GND with the Pi; use one regulated supply for the Pi + board,
or an isolated external display supply with a common ground and no tied 5V
rail. Do not reboot until the display is physically fitted and power wiring is
checked.

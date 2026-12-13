# Handoff — Adelaine

| Item | Detail |
| --- | --- |
| Host / IPv4 | `adelaine` · DietPi static **`10.0.0.241/24`** on Breakdown |
| Capture | `adelaine-camera.path` → 1 Hz stills while `/dev/video0` exists |
| HTTP | `/media/latest`, `/control?cmd=…` |
| BLE | `adelaine-ble.service` · name `adelaine` |
| Boot | `adelaine-boot.service` → BT/BLE + `adelaine-net connect home` + lighttpd |

## Commands

```sh
adelaine-net connect home|hotspot | disconnect | status | scan
./fleet/adelaine/deploy.sh          # when reachable at 10.0.0.241
```

`adelaine-net connect home` associates Breakdown, then applies the static address from `/etc/network/interfaces.d/wlan0.conf` with `ip addr` (avoids ifup/`wpa-conf` leaving the link up with no IPv4).

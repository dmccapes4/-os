# Adelaine connection handoff — Gadget owns reconnection

## Current state (2026-12-12)

Adelaine has been deliberately disconnected from Krotoa's cellular hotspot.

- The automatic `krotoa-prefer-hotspot.timer` is stopped.
- `ifup@wlan0.service` is stopped.
- The running `wpa_supplicant` instance was terminated.
- `wlan0` is down, so Adelaine is no longer reachable at `10.42.0.199`.
- Krotoa's DHCP lease may remain in its lease file until expiry; the neighbor is stale,
  not active.

The saved Wi-Fi profiles remain on Adelaine for Gadget to manage:

- `Breakdown` — the normal home network profile (network id `0` when inspected).
- `Krotoa` — the cellular hotspot profile (network id `1` when inspected).

No Wi-Fi passphrase is stored in this handoff or in Git.

## Ownership rule

Gadget is now the connection owner. Do not re-enable
`krotoa-prefer-hotspot.timer`, and do not run `krotoa/tools/connect_adelaine_hotspot.py`
as part of Gadget startup. BLE commands should decide when Adelaine's interface and
supplicant are started, which profile is selected, and when the interface is brought
down again.

## Gadget quick commands (authoritative)

Terminal face buttons / `adelaine.sh`:

| Button | Command | Role |
| --- | --- | --- |
| **A** | `setup` | BLE→Breakdown, start capture+lighttpd, confirm `/media` |
| **B** | `retrieve` | Fetch `/media/latest` fullscreen |
| **X** | `monitor` | Wi-Fi + service + media status (BLE if offline) |
| **Y** | `recover` | Reconnect home over BLE, restart stack, LED off, confirm media |
| **L/R** | scroll | Terminal scroll only — not radio |

**Adelaine Radio** (explicit menu — not on R): System menu → **Adelaine Radio**, or Terminal **Flag → Script Deck → Start**. Then **[A]** home · **[B]** hotspot · **[X]** disconnect · **[Y]** rescan.

Extra (Script Deck bind/run): `disconnect`, `led`, `adelaine_radio`. Hotspot remains explicit-only (radio **[B]**).

Wi-Fi scan: BLE write `scan` → status `ok scan Breakdown:-55 NETGEAR76:-74 …` (DietPi static `10.0.0.241` is never rewritten).

```text
connect(home)     -> enable/start wlan0, select Breakdown, obtain DHCP
connect(hotspot)  -> enable/start wlan0, select Krotoa, obtain DHCP  (never default)
disconnect        -> stop DHCP, terminate/disconnect supplicant, bring wlan0 down
status            -> report interface state, SSID, address, and default route
```

The hotspot path, when intentionally selected, is:

```text
SSID       Krotoa
gateway    10.42.0.1
Adelaine   10.42.0.199 (reserved by MAC d8:3a:dd:73:bc:22)
```

The home path is the normal `Breakdown` profile. Do not assume the old `Twinkle`
name; the live Adelaine configuration reported `Breakdown`.

## Validation commands

Run these locally on Adelaine after Gadget changes the state:

```sh
wpa_cli -i wlan0 status
ip -4 addr show dev wlan0
ip -4 route show default
systemctl is-active krotoa-prefer-hotspot.timer
```

Expected disconnected state: no completed WPA association, no IPv4 address on
`wlan0`, no default route, and the preference timer inactive.

Expected hotspot state: `ssid=Krotoa`, `wpa_state=COMPLETED`,
`ip_address=10.42.0.199`, and a default route through `10.42.0.1`.

## Operational note

The old automatic timer was useful for the initial hotspot qualification, but it
conflicts with BLE-driven control: a 30-second background scan can undo an explicit
disconnect or home-network selection. Keep it disabled while Gadget is the owner.

## Implemented interface (repo)

| Layer | Path | Role |
| --- | --- | --- |
| Wi-Fi verbs | `fleet/adelaine/bin/adelaine-net` | `connect home\|hotspot`, `disconnect`, `status` |
| BLE GATT | `fleet/adelaine/bin/adelaine-ble-agent` + `adelaine-ble.service` | Advertise `adelaine`; write UTF-8 cmds |
| HTTP | `/control?cmd=connect-home\|…` | Same verbs once Wi-Fi is up |
| LED boot | `adelaine-led-boot.service` | Force `camera_led` from `/etc/adelaine.conf` (default off) |
| Gadget central | `gadget/handheld/scripts/adelaine_ble_cmd.py` | Needs `bleak` |
| Terminal | A connect-home · B latest · X LED · Y disconnect | `Makefile` + `install-handheld.sh` |

BLE payloads: `home`, `hotspot`, `disconnect`, `status`, `start`, `led-toggle`, `led-off`, `ble-off`.

### Chicken-and-egg deploy

Adelaine is offline, so `./fleet/adelaine/deploy.sh` cannot SSH until Gadget brings
`Breakdown` up **or** the stack is copied onto the SD card / serial console once.
After the first install, `adelaine-ble.service` should stay up with `wlan0` down so
Gadget can reconnect without SSH.

### Green LED blinking after reboot

Expected until `adelaine-led-boot.service` is installed and has run. Default config is
`camera_led=off` (UVC LED1 Mode `0`). Mode `2` is hardware blink; capture without the
boot unit leaves the C270 in auto/on while streaming.

### Never default to Krotoa (cellular data)

The old installer wrote `priority=20` for `Krotoa`, so boot/`ifup@wlan0` preferred the
hotspot whenever it was visible. That is wrong under Gadget ownership.

Current policy:

- `Krotoa` block is `priority=0` + `disabled=1` until `adelaine-net connect hotspot`
- `krotoa-prefer-hotspot.timer` is **masked**
- `adelaine-wifi-boot.service` demotes Krotoa and brings `wlan0` down at boot
- `connect_adelaine_hotspot.py` no longer enables the prefer timer or priority=20

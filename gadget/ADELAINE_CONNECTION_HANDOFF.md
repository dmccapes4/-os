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

## Suggested Gadget interface

Expose one idempotent connection operation with an explicit target:

```text
connect(home)     -> enable/start wlan0, select Breakdown, obtain DHCP
connect(hotspot)  -> enable/start wlan0, select Krotoa, obtain DHCP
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

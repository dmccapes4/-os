# Krotoa cellular and hotspot operation

Current policy: **on demand**, 14 December 2026 (Pacific). The SIM retains its
existing cellular setup; the Wi-Fi hotspot is normally off. Photo requests
briefly use it only when Adelaine cannot be reached over the home network.
See [PHOTO_REQUESTS.md](PHOTO_REQUESTS.md) for the complete sequence.

## Network inventory

| Link | Address / owner |
| --- | --- |
| Krotoa USB maintenance | Phone `172.16.43.1/24`; workstation `172.16.43.2/24` |
| Krotoa hotspot | SSID `Krotoa`, gateway `10.42.0.1/24`, profile `krotoa-hotspot` |
| Adelaine on hotspot | `10.42.0.199/24`, reserved for MAC `d8:3a:dd:73:bc:22`; assigned by DHCP |
| Adelaine at home | Breakdown, `10.0.0.241/24`, last known DHCP address |
| Gadget at home | Last verified `10.0.0.159`; not a permanent guarantee of DHCP allocation |
| Krotoa home profile | `krotoa-home`; separate from its AP, not automatically activated |

NetworkManager + iwd manage the phone's Wi-Fi. NetworkManager's shared IPv4
mode uses dnsmasq and nftables. ModemManager manages the original Qualcomm
modem. The previously qualified cellular profile is `krotoa-cellular`, with
Family Mobile APN `TRACFONE.VZWENTP`; the photo work preserved it. SIM activation
and cellular registration are separate from Wi-Fi association and DNS.

The phone uses its own signed firmware and modem storage. Do not copy Reef's
or another handset's calibration/identity files. See the dated
[cellular bring-up history](HOTSPOT_HISTORY.md) for the FSG repair and evidence.

## Idle and transfer behavior

- `krotoa-hotspot.service` is disabled. Its old supervisor is a manual tool,
  not the current boot policy.
- Adelaine's `krotoa-prefer-hotspot.timer` is disabled. Adelaine saves Krotoa as an ordinary
  autoconnect network and can roam to it when available. No custom rank or
  disabled-profile rule is applied; the phone AP itself remains on demand.
- During a photo transfer, the phone's AP guard expires after 150 seconds.
  Adelaine independently expires its visit after 180 seconds and runs return
  cleanup. Cleanup takes additional time; these are not battery-off deadlines.
- A completed transfer restores the phone's prior Wi-Fi connection/radio state.
  The verified final test started and ended with Wi-Fi disabled.
- Cellular remains available for outbound HTTPS. Its energy use, including the
  remote stream's 30-second heartbeat, has not been measured.

No continuous scan, automatic home-to-hotspot roaming timer, or periodic photo
request should be added to compensate for a failed connection.

## Inspect without activating

On Krotoa:

```sh
nmcli -f NAME,TYPE,DEVICE connection show --active
nmcli radio wifi
systemctl is-active krotoa-hotspot.service krotoa-photo-ap-deadline.service
journalctl -u NetworkManager -u ModemManager -n 50 --no-pager
```

On Adelaine:

```sh
adelaine-net status
systemctl is-active adelaine-visit.service krotoa-prefer-hotspot.timer
```

An old DHCP lease alone does not establish that Adelaine is still connected.
Use current interface status and reachability. Its home address must not be
left assigned while it is connected to Krotoa.

## Manual hotspot sessions

For an intentional longer session, on Krotoa:

```sh
nmcli radio wifi on
systemctl start krotoa-hotspot.service
```

Then explicitly select the hotspot on Adelaine with
`adelaine-net connect hotspot` or the Gadget BLE control. This manual path has
**no photo-visit deadline**. The photo helper refuses to take over a manually
active hotspot. End the manual session explicitly:

```sh
# Adelaine first:
adelaine-net connect home
# Krotoa:
systemctl stop krotoa-hotspot.service
nmcli connection down krotoa-hotspot
nmcli radio wifi off
```

Do not enable the persistent watcher at boot for the on-demand setup. These
commands are operating instructions, not a request to repeat hardware tests.

## Credentials, recovery and rebuilds

The private phone profile lives at
`/etc/NetworkManager/system-connections/krotoa-hotspot.nmconnection`; Adelaine's
network block lives in `/etc/wpa_supplicant/wpa_supplicant.conf`. Do not commit
either PSK. The photo installer derives and transfers the Pi network credential
without printing it and backs up the original Pi configuration.

For a failed photo visit, use the recovery commands in
[PHOTO_REQUESTS.md](PHOTO_REQUESTS.md). For ordinary device updates, use SSH
and targeted installers; no flash or rootfs recreation is needed.

[HOTSPOT_HISTORY.md](HOTSPOT_HISTORY.md) retains the original always-on tests,
manual flash instructions and old addresses for historical reference. They
are not the current deployment procedure. Current helpers are staged by the
builder, but no new image was built or qualified during this photo work.

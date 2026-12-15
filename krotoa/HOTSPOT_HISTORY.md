# Krotoa cellular and hotspot history

Archived during the documentation refresh on 14 December 2026 (Pacific).
These are dated observations and superseded procedures, not the current operating
runbook. Use [README.md](README.md), [HOTSPOT.md](HOTSPOT.md), and
[PHOTO_REQUESTS.md](PHOTO_REQUESTS.md) for current operation. Older image hashes
and validation results apply only to the exact builds described below.

---

# Krotoa cellular internet and Adelaine hotspot

## Current policy — 14 December 2026

Camera requests now use a temporary hotspot and SSH. The persistent hotspot
watcher and Adelaine's automatic preference timer are disabled. Both saved
profiles require explicit activation. See [PHOTO_REQUESTS.md](PHOTO_REQUESTS.md)
for deployment, failure deadlines, and the remaining public-origin issue.

The sections below describe the earlier always-on build and its manual
recovery tools. Do not enable the watcher or run the old automatic preference
installer when using on-demand photo requests. The current Pi home address
is `10.0.0.241` on Breakdown; its reserved hotspot address is `10.42.0.199`.

## Minimal console + hotspot build (`krotoa-0.0.1`) — 10 December 2026

Krotoa runs a clean Debian 12 Bookworm ARM64 console + hotspot build on the `51 GiB`
`KROTOA_ROOT` `userdata` filesystem, powered by `0.0.1-krotoakernel`
(`CONFIG_BT_LE=y`, `CONFIG_UHID=y`, `CONFIG_FRAMEBUFFER_CONSOLE=y`, nftables
NAT/masquerade, `cw2217_readonly` + `krotoa_charger`, `ipa`, `rmnet`, `ath10k_snoc`).

- **No RAM rescue Linux needed:** U-Boot (`tools/build_uboot_krotoa.py`) retains
  native `CONFIG_FASTBOOT_FLASH=y` and `CONFIG_FASTBOOT_FLASH_BLOCK=y` (`scsi 4`).
  `tools/flash_krotoa.py --flash` writes `boot-krotoa-0.0.1.img` to `boot_b`,
  boots `u-boot-flasher-0.0.1.img` in RAM, flashes `krotoa-0.0.1.sparse.img`
  directly to `userdata` via standard `fastboot flash userdata`, and runs
  `fastboot continue` straight into Linux.
- **On-screen `tty1` command line + banner (`krotoa-console.service` + `krotoa-tty1-banner`):**
  boots into an interactive root Bash prompt on `tty1` (`Uni2-TerminusBold24x12`
  font, `consoleblank=0`), printing Krotoa's live IPv4 address, hostname, SSH
  endpoints, and `Krotoa` hotspot SSID/password at runtime, with full `apt`
  configured (`bookworm`, `bookworm-updates`, `bookworm-security`).
- **Hotspot-first Wi-Fi:** `krotoa-home.nmconnection` has `autoconnect=false` so
  `wlan0` always serves `krotoa-hotspot` (`ssid=Krotoa`, `10.42.0.1/24`) on boot.
- **Drop recovery with bounded wakeups:** `krotoa-hotspot.service` runs the
  lightweight `krotoa-hotspot-watch` supervisor. It checks the AP once per
  minute and re-activates the saved NetworkManager profile only when the AP is
  no longer attached; it does not spin or restart NetworkManager.
- **Adelaine automatic preference (`tools/connect_adelaine_hotspot.py`):** syncs
  `Krotoa` credentials (`priority=20` above `Twinkle`) and installs
  `krotoa-prefer-hotspot.timer` on `adelaine` (`Pi Zero 2 W`) so `ifup@wlan0` +
  `dhclient` automatically roam up to `Krotoa` (`10.42.0.199`) whenever `Krotoa`
  is in range and fall back cleanly to `Twinkle` when `Krotoa` is off.

Build and flash commands (inside `krotoa/`):

```sh
docker run --rm -e HOST_UID=$(id -u) -e HOST_GID=$(id -g) -v "$PWD:/work" -w /work krotoa-builder:v0.0.1 ./tools/build_krotoakernel.sh
docker run --rm -e HOST_UID=$(id -u) -e HOST_GID=$(id -g) -v "$PWD:/work" -w /work krotoa-builder:v0.0.1 python3 /work/tools/build_uboot_krotoa.py
docker run --rm --privileged -e HOST_UID=$(id -u) -e HOST_GID=$(id -g) -v "$PWD:/work" -w /work krotoa-builder:v0.0.1 python3 /work/tools/build_krotoa_hotspot.py
python3 ./tools/flash_krotoa.py --flash
```

## Initial tested configuration — 8 December 2026

Krotoa uses its original Qualcomm modem firmware, ModemManager/QMI over QRTR,
NetworkManager with iwd, and Linux rmnet/IPA. The active data APN is
`TRACFONE.VZWENTP`. The SIM registers on Verizon LTE, through the operator's
Family Mobile plan. No SIM identifiers, account numbers or passwords belong in
this repository.

NetworkManager shares IPv4 through `nftables` and its private `dnsmasq` process.
`nftables` 1.0.6-2+deb12u2 was installed with operator approval; dnsmasq-base
2.90-4~deb12u2 was already installed. The source package list includes both for
future builds. The kernel's NAT support is built in; no new kernel module or
generic module loader was installed. NetworkManager logs unsuccessful attempts
to load optional FTP/IRC/SIP/TFTP/PPTP/H323 helpers because modprobe is absent.
These do not prevent the verified DNS/HTTPS traffic.

- Hotspot SSID: `Krotoa`, WPA2/CCMP, 2.4 GHz channel 6.
- Phone gateway/DNS: `10.42.0.1/24`.
- Pi `adelaine`, Raspberry Pi Zero 2 W: reserved `10.42.0.199`.
- Pi's existing DietPi/ifupdown DHCP and wpa_supplicant remain in use. Its
  existing home Wi-Fi network is preserved; the hotspot has priority 20.
- Krotoa's home Wi-Fi profile remains available but is disconnected while its
  Wi-Fi interface serves the hotspot. Its internet uplink is cellular.
- Cellular and hotspot connections are marked metered. This is advisory, not
  a hard data cap. Qualification used small HTTPS HEAD requests, not a speed test.

## Why the modem started working

The old service supplied the **entire ext4 FSG partition** as the modem's FSG
file. Inspection of this handset's original Motorola `rmt_storage` executable
showed its `mot_open_gzfsg` product/radio selection. For this RET, single-SIM
handset the selected file is `fogona_ret.img.gz` inside that filesystem.

The approved erofs-utils reader runs only in `krotoa-stock-reader:20261208`.
The inspected vendor image is an unmerged snapshot base, not a flashable updated
vendor image. Its references were corroborated by the live FSG test.

The selected gzip decompresses to 86,952 bytes, SHA-256
`b8d4c7eef11c18b484ab4b266af8bb97ceebf6d50aa760c5f8008139c4616165`.
With that file and the handset's own previously installed persist files, USIM
became ready and LTE registration succeeded. `tools/seed_modem_storage.py`
seeds private working copies once into `/var/lib/krotoa/modem-storage/`.
`krotoa-radio` validates them before running `rmtfs` against those files.
Original FSG/FSC/modemst partitions remain unchanged. Do not reseed existing
working storage or substitute another handset's identity/calibration.

`config/cellular-fsg-image-probe-20261208.json` preserves the bounded experiment,
including its automatic rollback to the old service. Its final unregistered
state is that rollback, not the installed configuration. The authentication
failure text embedded in that receipt was read from an existing report without
recording its timestamp. It does not independently date that failure. The live
report now has a 19:45:09 UTC timestamp, before the persistent installation at
19:47, and was not rewritten during the successful service restarts. PDC still
listed zero software configurations while LTE registration worked.

Blank/network-default APN tests resolved DNS but timed out opening TCP. Family
Mobile's official number lookup with device type Other returned “This device
does not require an update to its Access Point Name (APN) settings.” It did not
provide an explicit APN. `TRACFONE.VZWENTP`, documented in TracFone-family support,
was subsequently tested. Following a radio restart with the persistent files,
LTE-bound DNS and HTTPS passed. Because the restart and APN both changed, this
does not isolate either as the sole cause of the earlier TCP failures.

## Persistence and recovery

The cellular profile reconnects automatically, with unlimited NetworkManager
activation retries. The hotspot needs explicit activation: NetworkManager
1.42's iwd backend deliberately declines AP autoconnect. The small enabled
`krotoa-hotspot.service` starts the saved profile when NetworkManager starts,
and is stopped/restarted with it. The bounded retry allows the radio interface
to appear during startup. It does not manage firmware or replace NetworkManager.

On Krotoa, explicitly switch back to home Wi-Fi with:

```sh
sudo systemctl disable --now krotoa-hotspot.service
sudo nmcli connection up krotoa-home
```

Return to hotspot mode with:

```sh
sudo systemctl enable --now krotoa-hotspot.service
```

To stop cellular data separately:

```sh
sudo nmcli connection modify krotoa-cellular connection.autoconnect no
sudo nmcli connection down krotoa-cellular
```

The hotspot password is in Krotoa's root-only file
`/etc/NetworkManager/system-connections/krotoa-hotspot.nmconnection`. The private
Pi snippet is `/var/lib/krotoa/hotspot/pi-network.conf`. Neither is in Git.
`tools/prepare_hotspot.py` can stage these on a new prepared phone, but refuses
to overwrite existing secrets and does not activate the connection itself.
Install the source service and DHCP reservation after staging; enable the
service only after a successful client test.

Adelaine's untouched original Wi-Fi files are backed up under
`/root/krotoa-hotspot-backup-20261208/`. To remove the hotspot profile on the Pi,
restore `wpa_supplicant.conf` from that directory to
`/etc/wpa_supplicant/wpa_supplicant.conf` and run
`wpa_cli -i wlan0 reconfigure`. Temporary recovery timers used for the first
handoff were cancelled after successful SSH and internet checks.

If both home Wi-Fi and the hotspot are available, the Pi can remain on home
Wi-Fi after a hotspot outage. Priority selects the hotspot during selection;
it does not force an immediate switch from an already working home connection.
Run `wpa_cli -i wlan0 reassociate` on the Pi to trigger selection again. This
fallback behavior was observed during the service restart test.

From a client joined to the hotspot, use `ssh root@10.42.0.199`. From the
workstation over Krotoa's USB cable, an SSH jump avoids changing host routing:

```sh
ssh -o HostKeyAlias=10.0.0.248 \
  -o 'ProxyCommand=ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/home/dylanmccapes/dev/kyrios-os/krotoa/artifacts/installation/bookworm-known-hosts-20261208 -W %h:%p root@172.16.43.1' \
  root@10.42.0.199
```

The Pi's host key is checked against its previously verified home address;
the workstation key is used end to end and is not copied onto the phone.

## Qualification limits and sources

The phone and Pi passed DNS/HTTPS checks with certificate verification. The
radio service restart restored SIM readiness and cellular automatically.
NetworkManager restart restored the hotspot using the added service. Full
phone power-cycle, long-term connection/charging endurance, voice/VoLTE and
SMS are not yet qualified with this configuration. Earlier network detach/SIM
events occurred during bring-up; a successful short test is not proof they
cannot recur. The Terminal/Search service stayed active during these checks.

Receipts: `config/cellular-data-verified-20261208.json`,
`config/hotspot-verified-20261208.json`, and
`config/cellular-storage-and-hotspot-installed-20261208.json`. The last receipt
checks installed service/helper hashes against these sources. To repeat the
small client test from the workstation, run `python3 krotoa/tools/verify_hotspot.py`
from the repository root; it uses the existing SSH keys and makes no settings
changes. `evidence/hotspot-service-restart-20261208.log` records startup recovery.

- [Family Mobile APN lookup](https://www.myfamilymobile.com/apn)
- [TracFone APN support](https://support.tracfone.com/en/brands/Apple/TFAPI7C/faq/1650317/)
- [NetworkManager 1.42 iwd AP-autoconnect policy](https://github.com/NetworkManager/NetworkManager/blob/nm-1-42/src/core/devices/wifi/nm-device-iwd.c#L1038-L1043)
- [NetworkManager GSM settings](https://networkmanager.dev/docs/api/latest/settings-gsm.html)

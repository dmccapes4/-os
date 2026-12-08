# Herrij — a small application router

**Deployed:** 7 December 2026, following the user's request to apply the remaining configuration and reboot. Added the two SPI display settings and the single relay service, then rebooted and verified the new boot. No packages or firmware were installed; the boot command line was preserved.

Herrij is the Raspberry Pi 5 router between the handheld clients and `heuristic-friction`. Krotoa starts with Rabbit Hole; Gadget is the Koine reader. Qwen3:8b runs on the workstation. The reader's Logeion/MorphGNT/narration processing belongs in application services, with credentials kept on the service host. Herrij forwards the needed application traffic and can later serve reader bundles/audio when that endpoint exists.

Later in the same day's radio-wiring session, the user reported Herrij returning to a red status light and SSH became intermittently unavailable. That power/startup issue remains unresolved; the successful deployment checks below describe the earlier verified boot. The user moved the RP2040 Pico to `home-system.local`, where its nRF24L01+ radio subsequently passed a RAM-only SPI register test after rewiring through a breakout board. See the [Pico radio diagnostic and hardware record](pico_nrf24_check/README.md).

## Current Bookworm baseline

- Confirmed Raspberry Pi 5 Model B Rev 1.0, Debian Bookworm (`VERSION_ID=12`), `aarch64`, kernel `6.12.119+rpt-rpi-2712`.
- SSH to `dylan@herrij.local` succeeds. The observed address is still `10.0.0.196`, with the same previously observed Pi Wi-Fi MAC. The fresh installation's changed SSH host key was recorded after that identity check; the old local trust file was backed up.
- Root storage is normal writable ext4. Boot configuration retains the stock settings plus the two-line SPI fragment. The command line has no `overlayroot=tmpfs` token and was unchanged by this deployment.
- The display now loads as `ili9486drmfb`, 480×320, 32-bit colour, currently `/dev/fb0`. The ADS7846 touch driver is bound. Physical confirmation of readable output on this Bookworm boot is separate from these software checks; the earlier visible-console confirmation belongs to Trixie.
- Python 3, NetworkManager, SSH and mDNS are present. Herrij resolves `heuristic-friction.local` to `10.0.0.82`.
- The canonical relay source and `herrij-relay.service` are installed. The service is enabled, running after reboot and listening on port 8742, with zero automatic restarts at verification. There is no second cron relay or nginx placeholder stack on this new image.
- On the workstation, Rabbit Hole is listening on port 8742, Ollama responds, and `qwen3:8b` is installed. No synthetic client was attached to that live bookmark connection during this check, so this is readiness evidence, not an end-to-end relay test.

An isolated relay instance using the exact installed source passed a bidirectional network round trip to the workstation. It used temporary ports and an echo endpoint so the production bookmark stream was not disturbed. This validates relay transport, not the unfinished phone application's search/bookmark interface.

Evidence: [clean Bookworm snapshot](/home/dylanmccapes/dev/kyrios-os/herrij/evidence/bookworm-20261207T215033Z/read_only_snapshot.json), [deployment receipt](/home/dylanmccapes/dev/kyrios-os/herrij/evidence/deployment-20261207T215912Z/receipt.json), [verified new boot](/home/dylanmccapes/dev/kyrios-os/herrij/evidence/deployment-20261207T215912Z/reboot_verified.json), [post-reboot checks](/home/dylanmccapes/dev/kyrios-os/herrij/evidence/deployment-20261207T215912Z/post_reboot_validation.json), [isolated network test](/home/dylanmccapes/dev/kyrios-os/herrij/evidence/deployment-20261207T215912Z/relay_network_test.json).

## Previous Trixie installation (before reimage)

- Raspberry Pi 5 Model B Rev 1.0, Raspberry Pi OS based on Debian 13 Trixie, kernel `6.18.65+rpt-rpi-2712`.
- `herrij.local`, observed address `10.0.0.196`; Wi-Fi, SSH and mDNS work. DHCP addresses are observations, not permanent configuration.
- Mostly stock `config.txt`, with only two active lines added for the SPI screen: `dtparam=spi=on` and `dtoverlay=piscreen,drm`.
- ILI9486 DRM display at 480×320, 16-bit colour, currently `/dev/fb0`; ADS7846 touch driver bound. The user confirmed readable console/login text. Touch interaction and calibration have not been physically tested.
- No desktop/X11 process was found. The screen does not currently need an X11 installation or framebuffer-copy service.
- Rabbit Hole's existing relay listens on port 8742. It starts from a user `@reboot` cron entry, appends to a file, and has no service-manager restart policy. The installed `forward.py` exactly matches the workstation source: SHA-256 `899cbd569728b524243674a2118cb616ef0d2366d6287ec712cb14a7daca918e`.
- nginx serves a placeholder `/health` response and `/media/`; it does not currently implement the Rabbit Hole or Koine-reader backend. Its health response does not prove the workstation is reachable.
- The boot command line contains `overlayroot=tmpfs`, but the actual root is writable ext4, not an active overlay. Do not infer that changes are being discarded from that token alone. A fresh baseline should omit that unexplained token and preserve its own generated root PARTUUID.

Evidence: [read-only snapshot](/home/dylanmccapes/dev/kyrios-os/herrij/evidence/20261207/read_only_snapshot.json), [visible display confirmation](/home/dylanmccapes/dev/kyrios-os/herrij/evidence/20261207/operator_confirmation.json).

## Recommended basic configuration

Use **Raspberry Pi OS (Legacy) Lite, 64-bit, Bookworm** for the deliberate rebuild. This is the Raspberry Pi-supported Debian-based image, with its stock kernel and firmware. It is currently offered on the [official downloads page](https://www.raspberrypi.com/software/operating-systems/). Trixie is not demonstrated to be the cause of a display failure here: this Trixie installation boots and its console is readable. Bookworm is the selected simpler baseline, not a proven fix for a currently broken screen.

For a future fresh installation, use Raspberry Pi Imager once to select the actual SD card and configure hostname `herrij`, user `dylan`, SSH key, locale and Wi-Fi. Keep the stock boot files. Add the [display fragment](/home/dylanmccapes/dev/kyrios-os/herrij/boot/display.conf) once under `[all]`, then perform one normal reboot and check the console. Both Bookworm and Trixie use `/boot/firmware/config.txt`. The stock 6.12 branch includes the `piscreen` DRM option; see its [overlay source](https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.12.y/arch/arm/boot/dts/overlays/piscreen-overlay.dts). The installed Bookworm kernel now loads that driver successfully.

That is the whole display change. Do not replace the default config, add speculative overlays, disable KMS, install a vendor driver stack or hardcode `/dev/fb1`. The cited historical guide was Pi-3-specific, but the actual Pi 5 setup already has working visible output. Retain what has been demonstrated.

Base services are SSH, normal NetworkManager networking, mDNS and **one Rabbit Hole relay**. Leave Qwen on the workstation. There is no need for IP forwarding, NAT, a new DHCP server, a desktop, video workers or phone-flashing packages to implement this application-router role on the existing LAN. Keep nginx only when a concrete reader/media HTTP route is needed.

## Single managed relay

The installed [systemd unit](/home/dylanmccapes/dev/kyrios-os/herrij/systemd/herrij-relay.service) runs the canonical relay with a restart policy and journal logging. It uses the verified user `dylan`, executable path and workstation hostname. These must be checked after any future fresh OS installation.

The fresh Bookworm image had no legacy cron entry or relay process to remove. The canonical source was installed at `/home/dylan/.local/lib/rabbit_hole/forward.py`, and the unit at `/etc/systemd/system/herrij-relay.service`. Both checksums were verified after reboot. For a future migration from an older image, remove only the relay's exact `@reboot` entry and stop that process before enabling the unit. Do not run both copies on port 8742. The relay has no additional Python dependency.

The pre-change boot files are backed up on Herrij under `/home/dylan/.local/state/herrij/deployment-20261207T215912Z/`, with matching local evidence in this repository. Deployment changed `config.txt`, added the relay source/unit and enabled the service; it did not replace `cmdline.txt`, alter partition IDs or change the base OS.

This relay forwards one TCP service. It is not yet a general API router for Gadget, and the desktop currently handles one Krotoa event client. Add a defined reader endpoint when Gadget's service interface is ready; do not claim the generic reader routing already works.

## What to discard from the old setup

The old live `ottentos/tools/herrij` and `ottentos/krotoa` paths were already absent at inspection; their historical files are in `evictions/-os`. No alternate directory was deleted to simulate that request. This clean `herrij` directory sits alongside `krotoa` and `gadget` as device integration, rather than under general tools.

Do not reintroduce the multiple raw-SD flashing wrappers, cross-machine image-download pipeline, automatic selection of `/dev/mmcblk0` or `/dev/sdX`, phone fastboot recovery files, or the large first-boot package bundle. One archived script also writes `wpa_supplicant.conf` to the boot partition even though that provisioning mechanism is unavailable from Bookworm onward; use Imager/NetworkManager instead. [Raspberry Pi setup documentation](https://www.raspberrypi.com/documentation/computers/getting-started.html#connect-to-a-wireless-network)

There is also a naming collision in the repository README: it labels the Pico 2 W meter as `herrij`. This profile uses the user's meaning, the live Pi 5 router. The Pico project was not renamed during this assessment.

## Small rebuild sequence

1. **Completed by the user:** install Bookworm Lite. SSH, Wi-Fi and persistent storage are verified. Preserve this clean baseline.
2. **Deployed:** add the two display lines and reboot. Display and touch drivers are verified; confirm visible text, orientation and touch interaction on this Bookworm installation.
3. **Deployed:** Python 3 and mDNS were already present. The single relay service starts at boot, and isolated network transport to the workstation passes. No package installation was needed.
4. Build the interactive Rabbit Hole phone client and its request/response backend. Verify search → bookmark → reopen with Qwen temporarily unavailable, then enable asynchronous model enrichment.
5. Connect Gadget's defined Koine-reader service through the same small router. Verify Logeion lookup, MorphGNT data and cached ElevenLabs narration separately from the boot/display setup.

All eight existing local Rabbit Hole tests passed during the initial assessment. `systemd-analyze verify` also accepted the unit on the Pi during deployment. Post-reboot checks confirm its enabled/running state, file checksums, and the display/touch driver bindings. These checks do not establish a deployed phone app or complete Gadget integration.

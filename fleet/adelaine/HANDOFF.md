# Adelaine handoff — 15 December 2026

**26 December 2026: the old card was erased, so everything below describes the previous system.**
Adelaine now runs a new DietPi (Debian 13) install with OpenSSH, FFmpeg and mjpg-streamer.
The old camera, screen, Grafo and BLE control services are not installed. `setup-card.sh` adds:

- Bluetooth and blessh (`wifi-extender-a17`, login `root`, listed keys only), so Minnakht can board it.
- Wi-Fi from boot. It joins Breakdown whenever it is in range and stays on; other networks can be
  added with `fleet-wifi up --ssid NAME --new --remember`.

Automatic joining has passed in the VM only; confirm it on the real Pi. Before that change, when Wi-Fi
was off until requested, these were checked on the real Pi on 26 December, from Minnakht: blessh commands and an interactive
shell, Wi-Fi staying up after the blessh session closes, a 20 MB `scp` from the workstation (about
7 s), and Wi-Fi switching off by its timer and by command. mjpg-streamer fails to start
(`init_VideoIn failed`) when no camera is attached. The camera (`349c:3601`, "HD video") must be put
in PC Camera mode on the camera itself; it then appears as UVC at `/dev/video0` (MJPEG to 1920x1080).
Capture verified 26 December: stills, 1280x720 video, and mjpg-streamer on port 8082 all work.
Frames were black apart from the camera's own timestamp, so check its lens/aim.

The authoritative operating guide is [README.md](README.md).
The [network recovery record](../../docs/audits/2026-12-15-network-recovery.md)
supersedes the older network policy below. Restart and a Wi-Fi-blocked Grafo reconnect test passed.

- DietPi Pi Zero 2 W; C270 camera; one JPEG per second by default (1 Hz).
- Home network: Breakdown; DHCP currently `10.0.0.240` (formerly `.241`); workstation identity `~/.ssh/id_adelaine`.
- Whisplay 240×280 framebuffer viewer is working. OSOYOO is retired.
- Grafo is paired/trusted/connected at `D1:E0:4C:41:A2:6D`; wake it for reconnect. Physical Ctrl+C-to-shell still needs confirmation.
- Gadget controls screen on/off, saved Grafo reconnect, camera start/stop and
  capture interval over SSH with BLE fallback. See its connection guide below.
- Lighttpd is disabled. Gadget and Krotoa retrieve files over SSH.
- Krotoa provides the DHCP reservation `10.42.0.199/24`. Adelaine uses ordinary
  saved-network roaming; BLE/Grafo do not wait for Wi-Fi. The AP is optional.
- Temporary photo visits retain a 180-second deadline and remember the actual
  prior SSID. No custom preferred-network timer runs.
- Historical 14 December local transfer copied `791.jpg`, returned home, and switched Krotoa
  Wi-Fi off. Further hotspot testing was stopped at the operator's request.
- Public health/cellular tests from 14 December are historical; this session
  qualified local hotspot DHCP and SSH, not the public photo-request endpoint.

Read [photo-request operations](../../krotoa/PHOTO_REQUESTS.md),
[Gadget's connection guide](../../gadget/ADELAINE_CONNECTION_HANDOFF.md), and
[Whisplay setup](whisplay/README.md) before changing their respective layers.

Current still capture has no automatic retention or motion detector. Do not
assume the earlier video offload/rotation plan is deployed for numbered JPEGs.
Routine changes use SSH and targeted file/service updates; a full fleet deploy
is available but is not needed for every edit.

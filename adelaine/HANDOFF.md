# Adelaine handoff — 15 December 2026

The operating guide for this DietPi installation is [DIETPI.md](DIETPI.md).
The [network recovery record](evidence/history/2026-12-15-network-recovery.md)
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

Read [photo-request operations](evidence/history/PHOTO_REQUESTS.md),
[Gadget's connection guide](../gadget/ADELAINE_CONNECTION_HANDOFF.md), and
[Whisplay setup](whisplay/README.md) before changing their respective layers.

Current still capture has no automatic retention or motion detector. Do not
assume the earlier video offload/rotation plan is deployed for numbered JPEGs.
Routine changes use SSH and targeted file/service updates; a full fleet deploy
is available but is not needed for every edit.

# `gadget/` — RetroFlag GPi Case 2W (Raspberry Pi Zero 2 W)

Minimal boot overlay configuration and on-device service scripts for running **Raspberry Pi OS Lite (64-bit)** on a Raspberry Pi Zero 2 W (512 MB RAM, 2.4 GHz Wi-Fi) inside a RetroFlag GPi Case 2W.

## Directory layout

```text
boot/
  gpicase2w-config.txt        DPI 640x480 RGB666 display timings + GPIO 26 shutdown overlay
on-device/
  install-gpi-lite.sh         Installs retroflag-safe-shutdown.service and gpi-sync.timer on the Pi
  safe-shutdown-gpi2w.py      GPIO 26 power-switch listener + GPIO 27 power-enable hold
  wifi-fix-on-pi.sh           Diagnostic & NetworkManager reload helper for 2.4 GHz Wi-Fi on the Pi
sync.env.example              Template for /etc/gpi-reader/sync.env (bundle URL + target directory)
cache/                        Gitignored local OS image cache (*.img.xz)
```

## Provisioning workflow

1. **Flash standard Raspberry Pi OS Lite (arm64)** using **Raspberry Pi Imager**, configuring hostname, SSH, user credentials, and 2.4 GHz Wi-Fi directly in Imager's OS customization settings.
2. **Enable the GPi Case 2W LCD & power switch** (only when moving the Zero 2 W into the GPi Case — do not enable DPI routing while testing on bare-board HDMI):
   - Comment out `dtoverlay=vc4-kms-v3d` in `/boot/firmware/config.txt` if present.
   - Append the contents of [`boot/gpicase2w-config.txt`](boot/gpicase2w-config.txt) (`vc4-kms-dpi-generic` 640×480 timings and `gpio-shutdown` on GPIO 26) to `/boot/firmware/config.txt`.
3. **Install on-device services over SSH:**
   Copy `on-device/` and `sync.env.example` to the booted Pi and run:
   ```sh
   sudo bash install-gpi-lite.sh
   ```
   To enable periodic bundle pulls (`gpi-sync.timer`), copy `sync.env.example` to `/etc/gpi-reader/sync.env` on the Pi and set `GPI_SYNC_URL`.

## Hardware notes

- **512 MB RAM budget:** Do not install Chromium, Electron, or heavy desktop environments; target apps render directly via framebuffer/SDL2 or lightweight X11 + `xterm`.
- **2.4 GHz Wi-Fi only:** The Pi Zero 2 W radio does not support 5 GHz SSIDs. Use `on-device/wifi-fix-on-pi.sh` and `nmcli` to inspect NetworkManager state if association fails.
- **Battery-bay micro-USB:** Wired exclusively to the RetroFlag case gamepad MCU (`045e:028e`), not to the Pi's USB OTG data lines.

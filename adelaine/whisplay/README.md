# Adelaine Whisplay display and local console

## Armbian photo viewer

The `adelaine-whisplay-photo.service` viewer fits the latest saved JPEG to the
240×280 Whisplay screen and refreshes when a new JPEG is published. It detects
the framebuffer at SPI0 CS0 and uses tty2 for the Whisplay console. The bottom
of the photo view shows the active Wi-Fi or USB SSH addresses.

Press **Ctrl+C** on Grafo to open the local root shell. `capture` takes one
photo, `capture interval` shows the schedule, and `capture interval SECONDS`
sets the daytime interval. `sleep` pauses capture and `wake` resumes it.
Use `wifi-scan`, `wifi-connect ["saved profile"]`, `reboot`, or `commands`
for the shell command list. `make help` lists the Make targets and
`make ssh-addresses` shows the current addresses. `exit` or **Ctrl+D**
returns to the latest photo.

Run `preview` in the shell to see one live frame per second with no images
saved to disk. Scheduled capture pauses while preview has the camera.
Press **Ctrl+C** to end preview, restore the capture state, and return to the
shell. Then press **Ctrl+D** to return to the saved-photo viewer.

Run `screen-off` from the Whisplay shell to return to the viewer with the
panel and backlight off. **Ctrl+C** wakes the panel and opens the shell again.
From SSH, `make screen-off` and `make screen-on` control the panel. Capture
continues according to its schedule. The Whisplay RGB indicator starts off.

On the Pi, run these commands from the repository root with the original
240×280 SPI Whisplay HAT fitted.

```sh
sudo python3 -B adelaine/whisplay/activate.py
sudo install -m 755 adelaine/bin/adelaine-display adelaine/bin/adelaine-device adelaine/bin/adelaine-camera-worker /usr/local/sbin/
sudo install -D -m 644 adelaine/whisplay/whisplay-shell.rc /usr/local/lib/adelaine-armbian/whisplay-shell.rc
sudo install -m 644 adelaine/whisplay/adelaine-whisplay-photo.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable adelaine-whisplay-photo.service
```

The overlay loads on the next boot. To activate it during the current boot
when SPI0 CS0 is available, run:

```sh
sudo dtoverlay -d /boot/firmware/overlays mipi-dbi-spi spi0-0 speed=10000000 \
    width=240 height=280 width-mm=30 height-mm=37 \
    reset-gpio=4 dc-gpio=27 y-offset=20 write-only
sudo systemctl start adelaine-whisplay-photo.service
journalctl -u adelaine-whisplay-photo.service -n 10 --no-pager
```

## DietPi display and console

The OSOYOO panel has been retired. Do not run `adelaine-display-install`:
that legacy installer selects OSOYOO and is not for Whisplay.

Activated on Adelaine on 2026-12-14 (Pacific). The user confirmed a visible
Linux terminal followed by colour bars. Kernel reports `panel-mipi-dbid`,
240x280 RGB565, 480-byte stride, `/dev/fb1`. The camera viewer is enabled and
adapted to these dimensions. The user confirmed the photo and network overlay.
Grafo was paired again at `C7:46:29:5F:A2:6D` and the user confirmed connection.
Sending SIGINT to the viewer produced a local bash shell on tty1. Physical
Ctrl+C validation remains pending. Service stop now uses SIGHUP with a bounded
five-second timeout because an interactive shell ignores ordinary SIGTERM.

Boot configuration backup on device:
`/boot/firmware/config.txt.pre-whisplay-20261215T012229Z`.

Whisplay HAT (not HAT+) has a 240x280 ST7789 display. Physical pins 7, 13,
15 are reset, command/data, and active-low backlight respectively (BCM 4,
27, 22). SPI is bus 0, CS0, with a 20-row controller RAM offset.

## Native console path

Use the already-installed `panel-mipi-dbi` kernel driver and
`mipi-dbi-spi.dtbo`. This is an integration of the vendor LCD initialization
with the kernel's generic driver, not PiSugar's standard Python runtime.
The panel/console path has been visually verified on this device.

1. Generate `panel.bin` using `make_panel.py`, and stage it in `/lib/firmware`
   only after checking that no other panel firmware would be overwritten.
2. Back up the boot configuration and disable the OSOYOO overlay.
3. Add `config.txt` from this directory under an `[all]` section.
4. Reboot and identify the resulting framebuffer by name, dimensions,
   bit depth, and stride. Do not assume RGB565 or `/dev/fb1`.
5. Adapt `adelaine-display` to the observed framebuffer format and 240x280
   layout. Verify a colour-bar test visibly before testing camera images.
6. Map tty1 to that framebuffer, test Ctrl+C with Grafo, and then verify boot
   order: local display, Bluetooth keyboard, network services. Display must
   show an error/status screen even when no camera image or Wi-Fi is available.

Boot enables the backlight through the firmware GPIO directive. Runtime
`adelaine-ctl screen-off` pauses the display service, drives BCM22 high to
cut the backlight, and sends ST7789 display-off (0x28) and sleep-in (0x10).
`screen-on` sends sleep-out (0x11), waits 120 ms, then display-on (0x29),
restores the backlight and resumes the service. `screen-toggle` switches between
those states. Camera capture is independent. Restarting the display service or
rebooting restores the backlight. These controls require the installed `pinctrl` and mounted debugfs command
interface `/sys/kernel/debug/dri/spi0.0/command`. The commands go through the
bound kernel driver; no second userspace SPI driver is attached. This is
controller sleep, not a disconnected power rail; no zero-current claim is made.
The kernel accepts these commands but this write-only panel cannot report its
internal sleep state back. The user confirmed the panel was completely dark after this change on
14 December 2026.

Driver command interface: [Raspberry Pi Linux MIPI DBI](https://github.com/raspberrypi/linux/blob/rpi-6.12.y/drivers/gpu/drm/drm_mipi_dbi.c).
No audio driver or extra Python package was needed for this display path.

`activate.py` installs the generated firmware and backs up/updates config.txt
without rebooting. The regular fleet deployment installs the viewer but does
not change display overlays. Run `systemctl restart adelaine-display` to return
to the photo viewer after using the local shell.

## Daily use and diagnosis

Boot is ordered as display first, then Bluetooth/Grafo and network startup.
The display service does not depend on an internet connection. Capture keeps
the latest local JPEG available when Wi-Fi is down. The viewer and keyboard
are separate: a visible photo does not prove input events are reaching tty1.

Read-only checks on Adelaine:

```sh
systemctl status adelaine-display.service adelaine-grafo.service
journalctl -u adelaine-display.service -n 30 --no-pager
cat /sys/class/graphics/fb1/name
cat /sys/class/graphics/fb1/virtual_size
cat /etc/adelaine/grafo.conf
```

The service's `adelaine-display-prepare` step identifies the configured panel
and maps the console. Inspect its errors before writing arbitrary data to a
framebuffer. A white panel alone does not establish that the hardware is broken;
the overlay, controller initialization and connection must match the hardware.
Do not mix the OSOYOO and Whisplay initialization procedures.

Wake Grafo before testing Ctrl+C. Its boot reconnect is bounded, not a repeated
pairing loop. Restart `adelaine-grafo.service` for another reconnect attempt;
do not erase an existing working bond as the first step. Physical Ctrl+C and a
full cold-boot sequence remain separate qualification items.

For capture, SSH retrieval and current network policy, return to the
[DietPi operating guide](../DIETPI.md). The standard fleet deploy copies services and
the viewer, but does not automatically activate the hardware overlay.

References:
- https://docs.pisugar.com/docs/product-wiki/whisplay/overview
- https://github.com/PiSugar/Whisplay/blob/main/runtime/whisplay.py
- https://github.com/torvalds/linux/blob/master/drivers/gpu/drm/tiny/panel-mipi-dbi.c
- Adelaine's installed `/boot/firmware/overlays/README`, `mipi-dbi-spi` entry

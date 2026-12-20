# SPI display bring-up — 2026-12-14 (Pacific)

Physical output remains under investigation; a running service or registered
framebuffer is not proof of a working panel. User reported solid white.
The user also confirmed the direct colour-bar test remained white at 10 MHz.
The driver was then unbound/rebound once (with tty1 temporarily mapped back
to fb0), re-running its reset/initialization sequence before sending bars.
Visual confirmation of that final reset is pending.

Device observations:

- Vendor `osoyoo35b.dtbo` binds `fb_ili9486`; 480x320, RGB565, 960-byte stride.
- Dropped SPI from 16 MHz to 10 MHz using the vendor Zero 2 W troubleshooting guidance.
- `vcgencmd get_throttled` reports `0x0`.
- A direct RGB565 colour-bar write completed; SPI statistics reported bytes
  transferred and zero errors. SPI does not acknowledge receipt at the LCD.
- The `blank` attribute reads `4`, but writes to it return EINVAL. Do not
  interpret this cached value alone as proof of physical panel power state.
- tty1 now maps to fb1 using FBIOPUT_CON2FBMAP; terminal blanking is disabled.
- Framebuffers do not acquire systemd device units here. Startup therefore
  waits up to 15 seconds for the actual `/dev/fb1` file, rather than depending
  on `dev-fb1.device`.
- Display preparation precedes Bluetooth and the network boot helper. Image
  display uses local storage and has no Wi-Fi dependency.
- Grafo connection attempt is bounded to 15 seconds, with a 20-second service
  timeout. Pairing persists separately in BlueZ.

Reference: https://osoyoo.com/2026/01/29/rpi3-osoyoo-3-5-spi-screen-trixie-bookworm-system-complete-configuration-guide/

Boot config backup for this change:
`/boot/firmware/config.txt.pre-spi10mhz` on Adelaine.

The overlay uses GPIO25 for reset and GPIO24 for command/data, with SPI0 MOSI,
clock, and CE0. If direct colour bars remain white, verify these connections
and power with the Pi shut down before considering alternative drivers.

Physical header pins from OSOYOO documentation:

| Signal | Physical pin | BCM GPIO |
| --- | --- | --- |
| LCD data (MOSI) | 19 | 10 |
| LCD clock | 23 | 11 |
| LCD select (CE0) | 24 | 8 |
| LCD command/data | 18 | 24 |
| LCD reset | 22 | 25 |
| 3.3 V | 1, 17 | — |
| 5 V | 2, 4 | — |
| Ground | 6, 9, 14, 20, 25 | — |

Touch additionally uses physical pins 11, 21, 26. These are not required
to produce the colour bars. Pin numbers in this table are physical header
positions, not GPIO numbers.

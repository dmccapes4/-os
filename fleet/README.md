# `fleet/` — Device Services and Hardware Debug Configuration

Per-node services, operating guides and hardware instrumentation for the fleet.

## Contents

- [Laptop control console](console/README.md) — local HTML radio scans, USB inventory, device controls and visible command output.

- [Adelaine](adelaine/README.md) — Pi Zero 2 W DietPi camera, one JPEG per second by default, Whisplay local display, Grafo keyboard, SSH export and BLE controls. Lighttpd is disabled. [Krotoa](../krotoa/README.md) supplies a temporary hotspot only for explicit requests; [Gadget](../gadget/ADELAINE_CONNECTION_HANDOFF.md) handles nearby controls and local photo retrieval.
- [`valseir/openocd_bcm2712_swd.cfg`](valseir/openocd_bcm2712_swd.cfg) — OpenOCD configuration for attaching to `lirvol` (Raspberry Pi 5, quad-core Cortex-A76 `BCM2712`, `DAP_TAPID 0x4ba00477`) over SWD from `onyx` (`valseir`) using a CMSIS-DAP `DAP-Link V2` probe on the Pi 5 `J16` 3-wire debug header (`enable_jtag_gpio=1` required in `config.txt`).

## Usage (on `onyx` / `valseir`)

```sh
openocd -f fleet/valseir/openocd_bcm2712_swd.cfg
```

This exposes the OpenOCD command server on `localhost:4444` (`targets`, `halt`, `reg`, `resume`) and the GDB remote target on `localhost:3333` for `gdb-multiarch` without issuing a reset on connect. See inline comments in `openocd_bcm2712_swd.cfg` for verified `J16` conductor pinout and probe serial selection.

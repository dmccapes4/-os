# `fleet/` — Target Hardware Debug Configuration

Per-node hardware instrumentation configurations for the Raspberry Pi fleet.

## Contents

- [`adelaine/`](adelaine/) — Pi Zero 2 W DietPi still-capture + `lighttpd` media endpoints; see [`adelaine/HANDOFF.md`](adelaine/HANDOFF.md) for Krotoa hotspot provider/interface next steps.
- [`valseir/openocd_bcm2712_swd.cfg`](valseir/openocd_bcm2712_swd.cfg) — OpenOCD configuration for attaching to `lirvol` (Raspberry Pi 5, quad-core Cortex-A76 `BCM2712`, `DAP_TAPID 0x4ba00477`) over SWD from `onyx` (`valseir`) using a CMSIS-DAP `DAP-Link V2` probe on the Pi 5 `J16` 3-wire debug header (`enable_jtag_gpio=1` required in `config.txt`).

## Usage (on `onyx` / `valseir`)

```sh
openocd -f fleet/valseir/openocd_bcm2712_swd.cfg
```

This exposes the OpenOCD command server on `localhost:4444` (`targets`, `halt`, `reg`, `resume`) and the GDB remote target on `localhost:3333` for `gdb-multiarch` without issuing a reset on connect. See inline comments in `openocd_bcm2712_swd.cfg` for verified `J16` conductor pinout and probe serial selection.

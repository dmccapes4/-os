# `pico2w-meter/` — ROSC-Only BLE 5.2 Voltmeter & Crystal-Disciplined Clock (`RP2350`)

Clean-room C firmware for a Raspberry Pi Pico 2 W (`RP2350` + Infineon `CYW43439`) operating as a standalone Bluetooth Low Energy and `UART0` 3-channel ADC voltmeter and precision clock without an external `12 MHz` `XOSC` crystal or USB enumeration.

## Architecture

- **Crystal-less `ROSC` boot (`rosc_clocks.c`):** Standard `pico-sdk` startups hang in `xosc_init()` when the onboard `12 MHz` `XOSC` is absent or damaged. `pico2w-meter` links with `-nostartfiles` and `-Wl,--wrap=__libc_init_array`, configures the `RP2350` internal ring oscillator (`ROSC` at `DIV=1`, `~118 MHz`), sets `clk_ref = ROSC/10` (`<= 12 MHz` for guarded OTP reads) and `clk_adc = ROSC/3` (`<= 48 MHz`), and seeds initial frequency calibration against the internal `32.768 kHz` `LPOSC` via hardware frequency counter `FC0`.
- **BLE connection-event clock discipline (`rosc_clocks.c`, `ble_clock.c`):** A highest-priority `IO_IRQ_BANK0` observer timestamps rising edges on `WL_HOST_WAKE` (`GPIO 24`) driven by BLE connection events from the `CYW43439` radio's `37.4 MHz` (±20 ppm) quartz reference. Piecewise monotonic integration in Q28 fixed-point (`0.0037 ppm` resolution) continuously disciplines `ROSC` thermal drift (>1,400 ppm raw silicon shift) down to ~`1.3 ppm` long-term rate offset against NTP.
- **3-channel oversampled SAR ADC (`meter.c`):** Samples `GP26`–`GP28` (`ADC0`–`ADC2`), discarding the first conversion after each mux switch and averaging 16 samples per channel with `DIVIDER_GAIN = 2` rail reconstruction (`3300 mV` reference).

## BLE GATT service & command protocol

Advertises as **`Pico2W-Meter`** with primary GATT service `00007050-0000-1000-8000-00805F9B34FB`:

| Characteristic UUID | Properties | Role |
| --- | --- | --- |
| `00007051-0000-1000-8000-00805F9B34FB` | `READ \| NOTIFY` | Live newline-delimited JSON meter & clock telemetry |
| `00007052-0000-1000-8000-00805F9B34FB` | `READ` | Current `CLOCK` discipline status JSON |
| `00007053-0000-1000-8000-00805F9B34FB` | `WRITE \| WRITE_WITHOUT_RESPONSE` | ASCII command input (mirrored on `UART0` `115200 8N1`) |

Supported commands (`main.c`): `READ`, `CLOCK`, `PING`, `STREAM ON`, `STREAM OFF`, `LED ON`, `LED OFF`, `HELP`.

Example telemetry frame:

```json
{"uptime_ms":35892363,"raw":[3102,14,12],"rail_mv":[4998,23,19],"rosc_hz":118412090,"scale_ppm":-3412,"ble_sync":32493}
```

## Directory layout

```text
CMakeLists.txt          Pico SDK 2.2.0 (`pico2_w`, `picolibc`) build definition
main.c                  Main loop, command dispatcher, and periodic stream scheduler
meter.c / meter.h       ADC0..ADC2 mux-discarded 16x oversampler and rail_mv formatter
rosc_clocks.c / .h      ROSC bring-up, LPOSC FC0 seed, GPIO 24 IRQ hook, and Q28 clock integrator
ble_clock.c / .h        BTstack BLE peripheral server, GATT handlers, and connection-interval tracker
pico_meter_gatt.gatt    BTstack GATT database definition (`Pico2W-Meter`, service `0x7050`)
btstack_config.h        Single-connection BLE peripheral configuration
picolibc_compat.h       C++ header compatibility shim for picolibc builds
picolibc_runtime.c      Minimal freestanding runtime init wrapper
build_on_kali.sh        Clean-room remote build against upstream pico-sdk 2.2.0 on `onyx`
flash_on_kali.sh        SWD programming & verification via Raspberry Pi OpenOCD (`rp2350.cfg`)
tail_ble.py             Async `bleak` BLE client subscribing to `0x7051` and sending commands on `0x7053`
tail_ble_onyx.sh        Wrapper running `tail_ble.py` via `onyx`
tail_uart.sh            Local `115200 8N1` serial reader (`GP0`/`GP1`)
```

## Building, flashing, and streaming

Build against upstream `pico-sdk` `2.2.0` + `gcc-arm-none-eabi` / `picolibc` and flash over SWD via `onyx`:

```sh
./pico2w-meter/build_on_kali.sh
./pico2w-meter/flash_on_kali.sh
```

Stream live JSON telemetry or query clock lock state over BLE (requires `bleak` in a Python `.venv`) or `UART0`:

```sh
./pico2w-meter/tail_ble_onyx.sh
./pico2w-meter/tail_ble_onyx.sh CLOCK
./pico2w-meter/tail_uart.sh /dev/ttyUSB0
```

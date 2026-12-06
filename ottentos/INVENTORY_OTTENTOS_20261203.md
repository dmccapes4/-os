# Ottentos inventory

**Filed:** 2026-12-03
**Withdrawn page:** `../evictions/INVENTORY_OTTENTOS_20261203.md`

Ottentos is the 8 GB Raspberry Pi 5 put back to work after a 16 GB Raspberry Pi 5 replaced it. The board is a good node. Its job is managing peripherals. That is an arm of this system.

## Names

| Name | What it is |
| --- | --- |
| Ottentos | The kit. The Esteemed Eight. |
| πὗγὤγὄς | The 8 GB Raspberry Pi 5. |
| DarkConcealment | The BLE layer. |
| `fogona` | The Moto G Play 2024, `motorola,fogona`, Snapdragon 680 `SM6225`. |

LAN nodes have full access by request.

## The node

The board is the 8 GB Raspberry Pi 5. The Armor Lite V5 cooler covers the RAM chip. The back of the board is photographed: FCC ID 2ABCB-RPI5, IC 20953-RPI5. It is the node that manages the peripherals below.

A bare-metal Moto G Play 2024 will be connected as well. The bring-up record for that phone is `reports/REPORT_MOTO_G_PLAY_2024_BAREMETAL_C_ONYX_NETWORK_20261202.md`.

## The mini keyboard

[Fosmon Mini Keyboard with Touchpad](https://a.co/d/0ao3bP3y), model 23022KB, ASIN B00BX0YKX4. QWERTY, touchpad, single-color backlight, rechargeable battery, USB-C charge. The page lists Bluetooth 5.2 and a 2.4 GHz USB-A receiver. Size on the page is 6.38 in by 2.72 in by 0.49 in.

A custom OS will be built for it. Entering compose allows the letter. The keyboard then changes to the Ottentos system over the keys. If a key has no mapping for that letter, nothing happens.

## Keyboards already here

| | Logitech K540e | Verbatim KG-1005 |
| --- | --- | --- |
| Photos | `IMG_1938`–`IMG_1941` | `IMG_1942`–`IMG_1945` |
| Marks | M/N Y-R0012A. 3.0 Vdc, 75 mA. FCC ID JNZYR0012A. IC 4418A-YR0012A. | Model KG-1005. Re-order 96983. FCC ID E8HKG-1005. 3 V, 30 mA. Two AAA cells. |
| Radio | Logitech Unifying. The receiver is being built. | The USB stub dongle is lost. The keyboard and mouse do not connect. The shell will be opened. |

A second working keyboard is in use and was not photographed.

## Radio and debug

The Pico 2 W is the DarkConcealment radio (CYW43439).

| Photo | Board | As photographed |
| --- | --- | --- |
| `IMG_1957`, `IMG_1958` | DSD TECH SH-U09C5 | Selector jumper on 3.3 V. |
| `IMG_1959` | Black USB-UART, yellow jumper, header VCC GND TXD RXD RTS CTS | Yellow jumper bridges 5V and VCC. |
| `IMG_1960` | Waveshare Pi UART Debugger, out of the box | Pins as it ships for the Pi debug plug: 5V, GND, 3V3, GND, and RXD GND TXD. No jumper. |

## On the bench

- OSOYOO 3.5 in 480×320 SPI display, 26-pin HAT, barcode YD3524070441, glass HI454. Stack fit on the Pi 5 is untested.
- Two 32 GB A1 cards, SanDisk Ultra PLUS and Lexar. The OS for πὗγὤγὄς is not chosen. The OS for the Pi Zero 2 W is not chosen.
- Waveshare USB-to-audio dongle and two enclosures. Terminals marked VORN, VORP, VOLP, VOLN.
- Power is the heavy-duty one-male-to-three-female cord, with a 6-port adapter on one leg.

Also named, and not this step: the Pi Zero 2 W as an https job server on localhost that routes jobs to hardware; an Apple 20- or 22-pin Dock Connector to DSI FPC fit experiment on a port that is not the Pi 5 DSI; an Orange Pi that can control a Bambu Lab A1 mini.

```
VEKHALNEN 📻
vek (METAL, coined) + hal (PLACE, coined) + nen (NOW, coined)
— the 8 GB board, the peripherals on the bench, and the Fosmon that will carry the keys
 VEKHALNEN?
```

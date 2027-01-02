# LCD panel and HDMI board findings

What we learned on 30 December 2026 - 1 January 2027 while trying to run a spare mono panel (PJ3D608) on the HDMI board of a DXQ608-X04.

## Result

- The PJ3D608 **works partly**. It answers commands, wakes up, sleeps, and follows the Pi's video when it gets only 16 of the X04 settings and keeps its own defaults for the rest.
- It is **not usable as it is**. While awake it overloads the -5.5 V supply, and its flex cable gets too hot to touch within seconds. No setting we tried changed that.
- The HDMI board was never modified. All changes were made in RAM and disappear at power-off.
- **Recommended:** buy a bare DXQ608-X04. The board's firmware and the Pi's current screen mode already suit it.

## Hardware

| Part | What we know |
|---|---|
| Board microcontroller | WCH CH32F103C8T6 (STM32F103-like), 64 KB flash, not read-protected |
| Video chip | Toshiba **TC358870XBG** (HDMI to MIPI DSI). Confirmed by its marking and by chip ID `0x47` |
| Panel power chip | LPS (Lowpower Semiconductor) **LP3102QVF**. Makes AVDD and AVEE, see below |
| Debug header | From the pin nearest the CH32: 3.3 V, GND, SWDIO, SWCLK. Connect GND, SWDIO and SWCLK only |
| USB | The firmware also has a USB HID interface ("HDMItoDSI", `0483:5750`). Found in the code, never used |
| Panel driver chip | Himax family. Sellers list X04-type panels as HX8252-A; the PJ's own chip is not confirmed |

### Panels

| Panel | State |
|---|---|
| DXQ608-X04 (mono) | Worked on this board. Damaged during assembly |
| PJ3D608V3, sticker PJ3D608V6 (mono) | See above |
| DXQ608-X03 (mono) | **Do not connect it to this board.** It shorts +5.5 V to GND; drew 0.26 A without any command |
| LS055R1SX04 (RGB) | Working backup, with its own board. Needs the other screen mode on the Pi |

### 50-pin connector, X04 pinout

| Pin | Signal | Measured |
|---|---|---|
| 1, 2 and others | GND | |
| 3 | AVEE | -5.5 V |
| 4 | AVDD | +5.5 V |
| 38 | REST (reset) | 1.8 V, through about 10 kOhm |
| 39, 41 | VDD | 3.22 V |

These voltages are present only after HDMI is connected. Full pinout: `cad/DXQ608-X04-pinmux.png`.

### Panel power chip: LP3102QVF

The marking can look like "LP31020VF"; the datasheet gives it as `LPS` / `LP3102QVF`.

| | |
|---|---|
| Type | Two charge pumps, no coil |
| Input | 2.5-4.8 V |
| Outputs | AVDD +5.5 to +5.9 V, AVEE -5.5 to -5.9 V |
| Current | **120 mA typical on each output**, at 3.3 V in |
| Control | One enable pin (EN). No registers, so firmware can't adjust its voltages |
| Protection | Shuts down at about 145 °C |

AVEE is made by inverting AVDD, so a load on AVEE also loads AVDD.

What this means for the PJ3D608:

- Waking it adds about 0.29 A to the board's input. If the chip runs from a 3.3 V linear regulator and most of that current goes through it, its two outputs together deliver roughly 0.15 A (estimate, not measured).
- AVEE sags much more than AVDD, so most of that load is probably on AVEE, at or above the 120 mA rating.
- This fits an overloaded supply. It does **not** show whether the panel is damaged or simply needs more current than an X04. Its normal current would settle that.

## How the board starts

1. It waits for HDMI (blue LED blinking), then sets up the video chip (LED green).
2. It switches on the panel supplies and releases reset.
3. It sends the panel's settings, then "display on" (`0x29`) and "wake up" (`0x11`).
4. It starts the video.

The sequence and all settings are in a panel profile in flash, encrypted per board. The firmware decrypts it into RAM at power-on and runs it again each time HDMI is connected. That is why RAM changes survive unplugging HDMI, but not a power-off.

**X04 screen mode:** 540x2560 at 50 Hz, 89.75 MHz. Three mono pixels are packed into one RGB pixel, which gives 1620x2560.

### Control pins on the microcontroller

| Pin | Function | How sure |
|---|---|---|
| PA3 low | Switches VDD on. Off = 0 V, on = 3.22 V | measured |
| PB9 or PB10 low | REST is 1.8 V | measured (PB10 with a resistor attached) |
| PB11 or PB12 low | REST is 0 V | measured |
| PA4, PA7, PA8, PA9 | Used in the start sequence, probably the +/-5.5 V supplies and reset | not tested |

The X04 profile uses PB9. None of these pins changes the *voltage* of VDD.

## Panel registers

Register `B0` selects a page. The layout closely matches the Himax HX8279, whose datasheet is public, so the meanings below come from that related chip.

| Page | Contents | X04 settings |
|---|---|---|
| 00 | Basic setup, internal voltages (`BF` = VGH, `C0` = VGL) | 16 |
| 01 | How the chip's outputs connect to the glass | 45 |
| 02 | Brightness curve (gamma) | 44 |
| 03 | Scan timing | 25 |
| 06 | Unlock and special functions | 3 |

- All 133 X04 settings read back correctly from the PJ, so the chips are the same or closely related.
- 109 of them differ from the PJ's own defaults.
- Status: register `0A` reads `00` asleep, `10` awake, `14` awake with display on.

**Settings that gave video on the PJ** (page 00 only, everything else left at the panel's defaults):

```
B0=00 B2=12 B3=05 B4=40 B6=80 B9=08 BA=43 BB=A5 BC=09 BD=49 BE=28 BF=1E C6=BD CB=1F CC=08 CD=1F CE=08
```

## What we tried on the PJ3D608

Board powered with 5 V from a bench supply, current limit 0.55 A.

| Test | Picture | Current | Heat |
|---|---|---|---|
| Power only, no commands | none | 0.10-0.13 A | cool |
| X04 settings sent, not woken | none | 0.106 A | cool |
| Woken, no settings | not checked | 0.40 A | warm |
| Display on, video, no settings | dim stripes, about 3/4 of the panel brighter | 0.398 A | warmer |
| Display on, video, all X04 settings | evenly half-transparent, no image | 0.37-0.41 A | hot |
| Display on, video, **X04 page 00 only** | **follows the 1.5 s white/black pattern** | 0.398 A | too hot to touch |
| Woken, lowest VGH and VGL | not checked | not noted | not noted; -5.5 V still sagged |

We proved that the picture changes with the video. We did not check whether it is sharp, or complete across the panel.

### The heat

- The hot spot is at the corner of the flex with D1, C10 and C16-C19.
- Awake, AVEE drops from -5.5 V to -4.78 V. AVDD drops only about 0.16 V.
- With the lowest internal voltages it was the same: -4.8 V.
- D1 is a healthy Schottky diode (0.25 V / 1.8 V). C9, C10 and C16-C19 are not shorted (3.8-11 MOhm).

The load does not depend on the output map, gamma, timing, internal voltages or video. That suggests damage inside the chip or the glass, but it is **not proven**.

### VDD: an open question

The board gives 3.22 V. Sources disagree about what such a panel needs: two sellers list 2.8 V for X04-type panels, one lists 1.8 V, and the related HX8279 allows at most 2.1 V. The original X04 worked at 3.22 V. Testing the PJ at 1.8 V would need fine soldering.

## What we could and could not control

| Could | Could not |
|---|---|
| Read and decode the firmware and the panel profile | Change the VDD voltage |
| Choose which settings are sent, in RAM | Reduce the load on -5.5 V |
| Send commands to the panel and read its registers | Identify the PJ's exact chip: its ID registers read 0 |
| Wake it, put it to sleep, start and stop video | Confirm the PJ's pinout from a datasheet |
| Switch VDD and the reset level | |

## Traps we fell into

- **Current limit too low.** At 0.3 A the panel stayed cold and asleep, and every test from that day was misleading. Use 0.55 A.
- **Leftover charge.** Without a panel, VDD stays at 3.22 V long after it is switched off. Put a 10 kOhm resistor from the pin to GND.
- **That same resistor on REST** halves its reading to 0.9 V.
- **Pins 38 and 39 are easy to mix up.** 3.22 V is VDD, 1.8 V is REST.
- **Wrong screen mode on the Pi.** The X04 needs its own mode, not the RGB panel's.

## Datasheet search

No PJ3D608 datasheet, pinout or start-up code turned up in English or Chinese. The maker, Shenzhen PengJi Photoelectricity, has published full specifications for some of its other panels, so one probably exists and is worth asking for.

## Files

Firmware dumps and test scripts are in `~/x04-firmware` on the development PC. They are deliberately **not in this public repo**: they contain the manufacturer's firmware. Keep a backup of that folder.

| Script | Use |
|---|---|
| `state.sh` | Show the board's state, read-only |
| `ram_test.py A / S / restore / check` | Choose what is sent at start-up, in RAM |
| `mix_short.py 00` | Show video with X04 page 00 only, about 11 s, then sleep |
| `pages.py`, `page0.py` | Read the panel's settings while it sleeps |
| `volt_test.py` | Test lower internal voltages |
| `dump_board.sh <name>` | Read-only backup of another board |

The Pi is set to the X04 mode. To go back to the RGB panel, restore `/boot/firmware/config.txt.ls055-20261230` to `/boot/firmware/config.txt` and reboot.

## Sources

- [LP3102 datasheet (preliminary, 2018)](https://atta.szlcsc.com/upload/public/pdf/source/20200421/C517005_603C0DEA482298D49C4A683B370EB739.pdf)
- [TC358870XBG datasheet](https://www.mouser.com/datasheet/2/408/TC358870XBG_datasheet_en_20171025-1698958.pdf)
- [HX8279-D01 datasheet](https://www.kadidisplay.com/wp-content/uploads/2024/07/HX8279-D01_DS_v042.pdf) and [Linux driver](https://gbmc.googlesource.com/linux/+/01c93aa01c75e7a43f7f53229bcbecffac75eb84/drivers/gpu/drm/panel/panel-himax-hx8279.c)
- X04-type panel listings: [2.8 V](https://cn.alcdshopping.com/products/chitu-608-inch-1620x2560-2k-mono-lcd-screen-dxq608-x04-for-lcd-msla-3d-printer), [2.8 V, Tianma](https://www.panoxdisplay.com/tft-lcd/6-08-inch-1620x2560-monochrome-lcd-3d-printing.html), [1.8 V, with pinout](https://chance-display.com/product/6-08-6-inch-2k-monochrome-screen-mono-printer-lcd-mipi-interface-16202560-resolution-tft-display-with-hd-mi-board/)
- [PengJi product page](https://www.szpjgd.com/product/125.html)

# UV LED circuit

Draft, 2 January 2027. **Nothing here has been tested yet.** Values marked * are estimates to confirm on the bench.

## Why the old one failed

Three 10 W LEDs in series on one boost driver (LED-130909B, about 0.9 A) burned out one after another. The likely causes:

1. **Heat.** The LEDs sat on two strips of thermal tape with a seam under them, and their bases turned brown.
2. **Current spikes.** If an LED loses contact, a boost driver's output voltage climbs, then discharges into the LEDs when contact returns.
3. **Long exposures** through the RGB panel, which kept the LEDs on for minutes.

Do not power the old LED assembly again.

## How much light we need

Measured above the LCD on commercial printers ([Liqcreate](https://www.liqcreate.com/supportarticles/uv-intensity-lcd-405nm-3d-printer-chitu/)):

| Printer | Light |
|---|---|
| Elegoo Mars 2 (6.08" mono LCD) | 3.7 mW/cm² |
| Anycubic Photon Mono (similar LCD) | 4.6-4.7 mW/cm² |

**Target: about 3.5-5 mW/cm² above a mono LCD.**

Estimates* for our LEDs, over the 108 cm² LCD. They assume the LEDs turn 30-40% of their power into light, 50-70% of that reaches the LCD, and the mono LCD passes 5-8%:

| LEDs | Electrical power | Light above the LCD |
|---|---|---|
| 3 x 10 W at 0.6 A | 18 W | 1.3-3.7 mW/cm² |
| 3 x 10 W at 0.9 A | 27 W | 1.9-5.6 mW/cm² |
| 6 x 10 W at 0.6 A | 36 W | 2.5-7.5 mW/cm² |

Three LEDs at 0.6 A are a sound first build, probably with longer exposures than a commercial printer. **Six at 0.6 A** is the better target: cooler LEDs and more even light.

### Reference: PengJi 405 nm parallel light source

[Product page](https://www.szpjgd.com/product/119.html) ([archived copy](https://web.archive.org/web/20260119090937/https://www.szpjgd.com/product/119.html), because the site's certificate has expired):

| | |
|---|---|
| Screen size | 5.5"-6.23" |
| Size | 143.75 x 87.5 mm |
| Lens surface to LCD | 36-38 mm |
| Wavelength | 405 nm |
| Input | 12 V, 1-3 A |
| Output voltage | 18 V |
| Stated power | 100-252 W |

The stated power doesn't match the input: 12 V at 3 A is only **36 W**. The 100-252 W is probably the sum of the LED chips' maximum ratings. Use 12-36 W as the real figure. The page gives no light intensity.

Worth copying: many small LEDs with a lens array, 405 nm, and 36-38 mm between the lenses and the LCD.

## Circuit

Target: **two strings of three 10 W LEDs, 0.6 A per string**, about 36 W*. Build and test one string first.

| | A: green boost drivers | B: 36 V supply + LD50AJTC |
|---|---|---|
| Status | **try first** | fallback, and the better final design |
| Parts on hand | 2 drivers | LD50AJTC boards (count to confirm) |
| To buy | 2 resistors | 36 V supply (2 A or more), a switch rated 60 V or more |
| Input | 12 V, about 3.5 A* for two strings | 36 V, about 1.1 A* for two strings |
| Current setting | fixed by a resistor | knob |
| If an LED loses contact | output voltage may climb, then spike | can't exceed 36 V |

### A: one green driver per string

```
12V_IN + ── UV_LED + ──┬── DC_IN +  driver 1  LED+ ── LED ── LED ── LED ── LED-
                       └── DC_IN +  driver 2  LED+ ── LED ── LED ── LED ── LED-

DC_IN - of both ── UV_LED - ── MOSFET (GPIO26) ── 12V_IN -
```

- The stock current is about 0.9 A. Replacing `R270` (0.27 Ohm) with about **0.39 Ohm, 1 W** should give about 0.6 A*. Measure it.
- Leave the empty `R1` position open: a resistor there would raise the current.
- **Never connect a single LED** to this driver. It can't regulate below its 12 V input.
- Solder the wires between driver and LEDs. No plugs.
- Use A only if the driver passes bench test 1.

### B: one LD50AJTC per string

- It is a step-down driver, so its input must be higher than the LEDs need: 36 V for three in series (27-33 V*), or 12 V for a single LED.
- The boards are the 1 A version and accept up to 50 V.
- Do not connect 36 V to the shield.
- They have a PWM input for dimming. It must not be the only off switch: on the related PT4115 chip, a disconnected dimming pin means full brightness.

### Don't combine A and B

The green driver is a constant-*current* source, not a 36 V supply. Feeding an LD50AJTC from it puts two regulators in a row, which can fight each other and let the voltage between them climb.

### Rules for both

- Never connect or disconnect an LED while the power is on.
- Don't join the LED- wires of two drivers to each other or to GND.
- Fuse the supply.

## Switching

The NanoDLP shield wires `UV_LED +` straight to 12 V and switches the ground side with an IRFZ44N MOSFET. Its gate goes directly to GPIO26.

This has worked with one green driver, so **it stays as it is for now**. See [Later step: MOSFET](#later-step-mosfet).

The software turns UV off after a failed print and on an emergency stop (see `FINDINGS.md`). It can't do so if the Pi freezes, and FLOOD and TEST have no time limit.

## Mounting

1. Remove all tape and clean the heatsink with alcohol.
2. Thin layer of thermal paste, and at least two screws per LED.
3. Kapton tape under the LED tabs. Trim loose strands.
4. With the power off, check that no tab beeps to the heatsink.
5. Fan on whenever the LEDs are on.

## Wavelength

The spares are 395 nm. 405-410 nm is preferred for the final build: it usually passes through LCDs better and ages them less. Don't mix wavelengths. Compare them with resin drops before buying.

## Bench tests

**Wear UV-rated glasses and cover the LEDs.**

### 1. Green driver with no LEDs (decides between A and B)

1. Power off, LEDs disconnected. Clip the meter to LED+ and LED-, DC volts, range above 60 V.
2. Feed DC_IN with 12 V, limit 0.5 A. Read the voltage within a few seconds.
3. **Switch off at once above 45 V:** the capacitors are rated for 50 V.
4. Power off, then hold a 1 kOhm resistor across the output until it reads below 1 V.

| Result | Decision |
|---|---|
| about 40 V or less | continue with A |
| 40-45 V | prefer B |
| above 45 V | B. Don't use this driver |

### 2. Cooling, with one new LED

LD50AJTC from 12 V, supply limit 1 A, meter in series on its 10 A range. Turn the knob to minimum first.

| Current | LED voltage at 5 s | LED voltage at 5 min | Temperature beside the LED |
|---|---|---|---|
| 0.3 A | | | |
| 0.6 A | | | |
| 0.9 A (optional) | | | |

- **Good:** the voltage falls by 0.1-0.2 V.
- **Stop:** 60 °C beside the LED, or a fall of about 0.5 V.

### 3. One string of three new LEDs

On the chosen driver, 10 minutes. Record current, total voltage and temperature at 5 s, 1, 2, 5 and 10 min. Same stop limits, with about 1.5 V for the whole string.

### 4. Through the shield

1. 50 on/off cycles from the Pi. The current must not change.
2. After 2 minutes on, measure between `UV_LED -` and `12V_IN -`, and check how warm the MOSFET is. Above 0.3 V or hot: do the MOSFET step before adding the second string.

### 5. Two strings, then light

Repeat tests 3 and 4 with both strings. Then check evenness across the LCD area, and exposure through the LCD with resin drops.

## Later step: MOSFET

An improvement, not needed to start testing.

| Change | Why |
|---|---|
| IRFZ44N to **IRLB8721** (same pin order: gate, drain, source) | Made for low gate voltages. The IRFZ44N is specified at 10 V on its gate and gets 3.3 V |
| **10 kOhm** between gate and source | Keeps the light off when nothing drives the gate, for example with 12 V on and the Pi not powered |

- The IRFZ44N's headline ratings (tens of amps, about 100 W) need 10 V on the gate and a large heatsink. Without a heatsink, a part this size handles only about 2 W of heat.
- Measure the voltage across it (test 4). Its heat is that voltage times the current: 0.1 V at 3.5 A is 0.35 W and fine; 0.5 V is 1.75 W and too much.
- The IRLB8721 is rated for 30 V: fine for A, not for switching 36 V.

## To confirm

- [ ] Number of unused 10 W LEDs (3 for the first string, 6 in total, plus a spare)
- [ ] Number of LD50AJTC boards
- [ ] The 12 V supply's rating: about 3.5 A* for two strings, plus motor, fan and Pi
- [ ] Heatsink size and fan

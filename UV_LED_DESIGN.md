# UV LED circuit

Draft, 1 January 2027. **Nothing here has been tested yet.** Values marked * are estimates to confirm on the bench.

## Why the old one failed

Three 10 W LEDs in series on one boost driver (LED-130909B, about 0.9 A) burned out one after another. The likely causes:

1. **Heat.** The LEDs sat on two strips of thermal tape with a seam under them, and their bases turned brown.
2. **Current spikes.** If an LED loses contact, a boost driver's output voltage climbs, then discharges into the LEDs when contact returns.
3. **Long exposures** through the RGB panel, which kept the LEDs on for minutes.

Do not power the old LED assembly again.

## New circuit: one driver per LED

```
                 fuse 3 A
12 V (+) ─────────┬───────────────┬───────────────┐
                  │ VIN           │ VIN           │ VIN
              LD50AJTC 1      LD50AJTC 2      LD50AJTC 3
              LED+   LED-     LED+   LED-     LED+   LED-
               └─LED1─┘        └─LED2─┘        └─LED3─┘
                  │ GND           │ GND           │ GND
                  └───────────────┴───────────────┘
                                  │
                        shield UV_LED switch  <── GPIO26
                                  │
12 V (-) ─────────────────────────┘
```

The drawing shows the shield switching the negative side. **Check which side it really switches before wiring.**

| | Value |
|---|---|
| LED | 10 W, 9 chips (3 rows of 3), 9-11 V* |
| Current per LED | **0.6 A** (module maximum 1 A) |
| Heat to remove | about 18 W* in total |
| Current from 12 V | about 1.7 A* in total |
| Fuse | 3 A |

### Rules

- **Never join the LED- wires** to each other or to GND. Each pair goes only to its own driver.
- Set each driver's current **before** the final build, with its own LED and a meter in series.
- Never connect or disconnect an LED while the power is on.

### Why this design

- A step-down driver can't put out more than its 12 V input, so a loose contact can't build up a high voltage.
- If one LED fails, the other two stay on at their normal current.
- 0.6 A instead of 0.9 A means about a third less heat.
- It uses parts already on hand.

**Weak point:** 12 V leaves only about 1 V* to spare above the LED's voltage. If an LED can't reach 0.6 A, use a 36 V supply with one driver and three LEDs in series instead.

## Switching: keep it on the 12 V side

The LD50AJTC has a PWM input. It could dim the LEDs or switch them from the Pi, but **it must not be the only off switch**: on the closely related PT4115 chip, a disconnected dimming pin means full brightness. Check this on the module.

Keep the shield's switch as the main on/off, so the LEDs lose power when GPIO26 is low. The PWM input can be added later for dimming.

The software already turns UV off after a failed print and on an emergency stop (see `FINDINGS.md`). It can't do so if the Pi freezes, and FLOOD and TEST have no time limit.

## Mounting

1. Remove all tape and clean the heatsink with alcohol.
2. Thin layer of thermal paste, and at least two screws per LED.
3. Kapton tape under the LED tabs. Trim loose strands.
4. With the power off, check that no tab beeps to the heatsink.
5. Fan on whenever the LEDs are on.

## Wavelength

The spares are 395 nm. 405-410 nm is preferred for the final build: it usually passes through LCDs better and ages them less. Don't mix wavelengths. Compare them with resin drops before buying.

## Bench tests

**Wear UV-rated glasses and cover the LED.**

### 1. One LED

Supply: 12 V, limit 1 A. Meter in series on its 10 A range. Turn the knob to minimum first.

| Current | LED voltage at 5 s | LED voltage at 5 min | Temperature beside the LED |
|---|---|---|---|
| 0.3 A | | | |
| 0.6 A | | | |
| 0.9 A (optional) | | | |

- **Good:** the voltage falls by 0.1-0.2 V.
- **Stop:** 60 °C beside the LED, or a fall of about 0.5 V.

### 2. Dimming input

With the LED at 0.3 A, connect PWM to GND: it should go off. Disconnect it: note whether the LED comes back on.

### 3. Three LEDs

All three at 0.6 A for 10 minutes. Then 50 on/off cycles through the shield, and check that the current is unchanged.

### 4. Light

Check evenness across the LCD area, then exposure through the LCD with resin drops.

## To confirm

- [ ] Number of LD50AJTC modules (3 needed) and unused 10 W LEDs (3 needed, plus a spare)
- [ ] Which side the shield's UV_LED output switches, and its current rating (at least 3 A)
- [ ] The 12 V supply's rating, with the motor and fan also running
- [ ] Heatsink size and fan

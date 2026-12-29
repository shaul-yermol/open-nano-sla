# Code review findings

2026-12-29, reviewed at commit `7e0e308`.

## How the system works

Three Python programs on a Raspberry Pi run the printer and talk through named pipes. An HDMI LCD masks a UV light, and one stepper motor moves the print plate along Z.

| Part | Role |
| --- | --- |
| `mc.py` | Motor and UV control. Takes G-code from `/tmp/mcin`, replies on `/tmp/mcout`, drives GPIO through `pigpiod` |
| `print.py` | Runs the print, layer by layer |
| `display.py` | Touchscreen app. Unzips `.sl1` files from `/mnt`, starts `print.py`, receives progress through `/tmp/uiin` |
| `ui.py` | Screens and buttons used by `display.py` |
| `supervisor/` | Starts `pigpiod`, `mc.py` and `display.py` on boot |

For each layer, `print.py` shows the image, turns UV on, waits for the exposure time and turns UV off. It then raises the plate 10 mm and lowers it 10 mm minus the layer height.

## Manual start procedure

The `G28` homing call in `print.py` (line 388) is commented out on purpose. The printer is not fully calibrated yet, so homing and the first-layer gap are set by hand before each print:

1. Send `G28` to home to the bottom endstop.
2. Re-tighten the print plate bolts.
3. Move the head up 2–3 cm.
4. Pour in the resin.
5. Send `G28` again.
6. Send `G1` to move up 0.1–0.2 mm, which creates a thick first layer.
7. Start the print.

`print.py` must not home on its own while this procedure is in use: it would remove the gap set in step 6. `G1` moves also ignore the endstops, so the print relies on this starting position being right.

## Findings

Seven problems, most important first. The first two can leave the UV light on.

| # | Problem | Effect | Where |
| --- | --- | --- | --- |
| 1 | Failures call `os.abort()`, which skips the Python cleanup handler | If `M5` (UV off) fails, nothing tries again and UV can stay on | `print.py` 408, 416, 427, 431 |
| 2 | Opening the status pipe blocks, so the 60 s timeout in `send_gcode` does not cover it | A missed `OK` can hang the print forever. After `M3`, UV stays on | `print.py` 104–112 |
| 3 | `g_immediate_stop` is checked but never set | There is no working emergency stop | `mc.py` 158, 310, 436 |
| 4 | Moves stop when the endstop pin is high, but the status check reports "triggered" when it is low | `M119` and `--check` probably report the opposite of the real state, if homing works on the machine | `mc.py` 353–363, 428 |
| 5 | `.sl1` files are extracted to `/tmp/<name>` without clearing it first | A shorter re-slice with the same name can print leftover layers | `display.py` 181–182 |
| 6 | The G-code reader takes one line each time it opens the pipe | Later lines of a multi-line write can be lost, so the README's multi-command example is unreliable | `mc.py` 492–496, `README.md` 188 |
| 7 | Docs do not match the code | See below | `README.md` 68, 221, 253 |

Documentation mismatches:

- **Microstepping:** the README says 1/32 in one place and full step in another. The code uses 1/32.
- **Default speed:** the README says 600 µs. The code uses 2000 µs.
- **Missing scripts:** `.github/copilot-instructions.md` mentions `send_gcode_udp.py` and `test_queue_system.py`, which are not in the repository.

## Status

No fixes have been made. The findings come from reading the code; nothing was run on the printer. The CAD files and the scripts in `misc/` were not reviewed.

Finding 4 needs a check on the machine: press each endstop by hand and compare the `M119` report.

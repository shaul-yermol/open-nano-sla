# Code review findings

2026-12-29, reviewed at commit `7e0e308`. Line numbers refer to that commit.

## How the system works

Three Python programs on a Raspberry Pi run the printer and talk through named pipes. An HDMI LCD masks a UV light, and one stepper motor moves the print plate along Z.

| Part | Role |
| --- | --- |
| `mc.py` | Motor and UV control. Takes G-code from `/run/open-nano-sla/mcin`, replies on `/run/open-nano-sla/mcout`, drives GPIO through `pigpiod` |
| `print.py` | Runs the print, layer by layer |
| `display.py` | Touchscreen app. Unzips `.sl1` files from `/mnt`, starts `print.py`, receives progress through `/run/open-nano-sla/uiin` |
| `ui.py` | Screens and buttons used by `display.py` |
| `supervisor/` | Starts `pigpiod`, `mc.py` and `display.py` on boot |

For each layer, `print.py` shows the image, turns UV on, waits for the exposure time and turns UV off. It then raises the plate 10 mm and lowers it 10 mm minus the layer height.

## Manual start procedure

`print.py` does not send `G28` (home) on purpose. The printer is not fully calibrated yet, so homing and the first-layer gap are set by hand before each print:

1. Send `G28` to home to the bottom endstop.
2. Re-tighten the print plate bolts.
3. Move the head up 2–3 cm.
4. Pour in the resin.
5. Send `G28` again.
6. Send `G1` to move up 0.1–0.2 mm, which creates a thick first layer.
7. Start the print.

`print.py` must not home on its own while this procedure is in use: it would remove the gap set in step 6. `G1` moves also ignore the endstops, so the print relies on this starting position being right.

## Findings

Seven problems from the code review, most important first. All except number 4 are fixed; the first two could leave the UV light on (see UV safety).

| # | Problem | Effect | Where |
| --- | --- | --- | --- |
| 1 | **Fixed.** Failures called `os.abort()`, which skips the Python cleanup handler | If `M5` (UV off) failed, nothing tried again and UV could stay on | `print.py` 408, 416, 427, 431 |
| 2 | **Fixed.** Opening the status pipe blocked, so the 60 s timeout in `send_gcode` did not cover it | A missed `OK` could hang the print forever. After `M3`, UV stayed on | `print.py` 104–112 |
| 3 | **Fixed.** `g_immediate_stop` was checked but never set | There was no working emergency stop. See Emergency stop in the README | `mc.py` 158, 310, 436 |
| 4 | Moves stop when the endstop pin is high, but the status check reports "triggered" when it is low | `M119` and `--check` probably report the opposite of the real state, if homing works on the machine | `mc.py` 353–363, 428 |
| 5 | **Fixed.** `.sl1` files were extracted to `/tmp/<name>` without clearing it first | A shorter re-slice with the same name could print leftover layers | `display.py` 181–182 |
| 6 | **Fixed.** The G-code reader took one line each time it opened the pipe | Later lines of a multi-line write could be lost, such as in the README's multi-command example | `mc.py` 492–496, `README.md` 188 |
| 7 | **Fixed.** Docs did not match the code | See below | `README.md` 68, 221, 253 |

Documentation mismatches, now corrected:

- **Microstepping:** the README said 1/32 in one place and full step in another. The code uses 1/32.
- **Default speed:** the README said 600 µs. The code uses 2000 µs.
- **Missing scripts:** `.github/copilot-instructions.md` mentioned `send_gcode_udp.py` and `test_queue_system.py`, which are not in the repository.

## UV safety

UV is turned off in each of these cases:

| Case | What turns UV off |
| --- | --- |
| Print fails or is cancelled | `print.py` cleanup sends `M5` |
| `mc.py` does not answer `M5` | `print.py` writes the GPIO directly through `pigs`, after at most 25 s |
| `print.py` is killed or hangs | `mc.py`, 10 s after the exposure should have ended (`M3 P<ms>`) |
| Writing the GPIO fails | `mc.py` retries every second and reports `ERROR`, not `OK` |
| Emergency stop button is pressed | A script inside `pigpiod`, after 50 ms, even if `mc.py` hangs |
| `mc.py` is stopped | `mc.py` turns UV off as it exits |
| `mc.py` crashes | supervisor restarts it, and UV is turned off at startup |
| Touchscreen program is stopped with FLOOD or TEST on | `display.py` sends `M5` as it exits |

Software cannot turn UV off if the Pi freezes or `pigpiod` dies while UV is on. FLOOD and TEST have no time limit.

The normal print, cancel, `mc.py` stop and time limit cases were tested on the Pi by reading the UV pin, with no UV light connected. The killed `print.py`, frozen `mc.py` and failed GPIO cases were tested with a simulated GPIO. The last two cases in the table were not tested.

## Found on the device

Found on the Pi on 2026-12-29, with only the touchscreen connected.

### Fixed: pipes deleted while the programs run

`display.py` used 100% CPU, and `mc.py` could no longer receive commands.

- **Cause:** the Pi has no clock battery, so it booted with an old date (23 October) and created the pipes with it. Network time then moved the clock to 29 December. The daily systemd cleanup of `/tmp` removes files older than 10 days, so it deleted all four pipes. `display.py` then retried the missing pipe with no pause.
- **New location:** the pipes moved to `/run/open-nano-sla`, which has no age-based cleanup. `supervisor/tmpfiles.d/open-nano-sla.conf` creates the folder at boot, and `supervisor/install.sh` installs that file.
- **Layers too:** the unpacked layers of a print are in `/tmp` and could have been deleted during a print. They are now in `/tmp/open-nano-sla-job`, which is excluded from the cleanup and emptied before each print.
- **Recovery:** `mc.py` and `display.py` recreate a pipe that is deleted or replaced by a plain file, and wait 1 s after a pipe error.
- **Sending:** `print.py` never creates a missing pipe as a plain file. It retries until `mc.py` is reading, up to its timeout, so an `M5` (UV off) is not lost while a pipe is being recreated.
- **Joined commands:** commands sent without a newline that arrive together (`M3M5`) are split and all run.
- **One instance:** a second `mc.py` refuses to start, before it touches the GPIO. Before this, even `--check` during a print turned the UV and motor off.
- **Tested on the Pi:** the pipe and job folders survived a simulated cleanup. After the pipes were deleted by hand, both programs recreated them and answered commands. `display.py` used about 9% CPU.

### Fixed: blank touchscreen with the backlight on

The screen's RESET pin was not held high, and the code does not drive it. Connecting RESET to 3.3V (physical pin 17) fixed it. Software therefore cannot reset the screen; if it ever comes up blank after power-on, wire RESET to a free GPIO and reset it from `display.py`.

### Open: under-voltage

`vcgencmd get_throttled` reports `0x50005`: the supply voltage is too low and the Pi is throttled, even with only the touchscreen connected. Use a better 5V supply and a short, thick cable before connecting the motor, UV light and LCD.

## Status

- **Fixed:** findings 1, 2, 3, 5, 6 and 7, the deleted pipes and the blank touchscreen.
- **Open:** finding 4, and the under-voltage.
- **Not tested:** the new code has not been run with the motor, UV light or LCD connected. The emergency stop was tested by pulling GPIO27 low in software, not with a real button.
- **Not reviewed:** the CAD files and the scripts in `misc/`.

With nothing connected, both endstop pins read high because of external pull-ups. `G0` and homing therefore stop at once when an endstop is unplugged, which suits normally closed switches. `M119` reports the same state as OPEN.

Finding 4 needs a check on the machine: press each endstop by hand and compare the `M119` report.

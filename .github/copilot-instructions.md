# Copilot Instructions for open-nano-sla

## Overview
Controller for a DIY SLA resin printer on a Raspberry Pi 3B: Z axis, UV light, LCD mask and touchscreen. Python 3 scripts, no build system. See `README.md` for usage and G-code, and `FINDINGS.md` for known problems and UV safety.

## Components
- `mc.py`: motor controller service. Queues G-code from `/run/open-nano-sla/mcin`, reports on `/run/open-nano-sla/mcout`, and drives the GPIO through the `pigs` command (needs `pigpiod`). Only one instance can run.
- `print.py`: prints a folder of PNG layers. Shows each layer with `fbi`, and sends G-code with `send_gcode()`.
- `display.py`: touchscreen service. Unpacks a `.sl1` file into `/tmp/open-nano-sla-job` and starts `print.py`, which reports progress through `/run/open-nano-sla/uiin` and `/run/open-nano-sla/uiout`.
- `ui.py`: screens and buttons. `xpt2046.py`: touch driver.
- `supervisor/`: service definitions, `install.sh`, and the `tmpfiles.d` rules for `/run` and `/tmp`.
- `misc/`: calibration and test tools. `cad/`: mechanical design.

## Device
- The code runs from `/home/shaul/open-nano-dlp` on the Pi. Copy changed files there, then run `sudo supervisorctl restart mc ui`. Never restart them during a print.
- `display.py` uses the Python in `~/.python/rgb-display`; `mc.py` and `print.py` use the system Python.
- Logs: `/var/log/supervisor/mc.out.log` and `ui.out.log`. `print.py` logs to syslog unless started with `--use-console`.

## Rules
- **UV must go off however a program ends.** Every exposure uses `M3 P<ms>` with a time limit and is followed by `M5`. Check the result of `send_gcode()`. Never use `os.abort()` or `os._exit()` in `print.py`: they skip the cleanup.
- **The emergency stop must work without `mc.py`.** It is a script inside `pigpiod` (`ESTOP_SCRIPT` in `mc.py`). `mc.py` must not run without it. New G-codes are rejected during a stop unless listed in `ESTOP_ALLOWED`.
- A print pauses only in `wait_while_paused()`, with the plate raised and UV off. `display.py` controls it with `SIGUSR1` (pause) and `SIGUSR2` (resume).
- **Don't add homing to `print.py`.** The first-layer gap is set by hand before the print (see `FINDINGS.md`).
- `G1` ignores the endstops, `G0` stops at them. Z moves are relative.
- Send G-code with a newline at the end. Never create a pipe with `open(path, 'w')`: if the pipe is missing, that makes a plain file.
- Pipes live in `/run/open-nano-sla`, which is created at boot. New long-lived files in `/tmp` must be added to `supervisor/tmpfiles.d/open-nano-sla.conf`, or the daily cleanup can delete them.
- GPIO pins and motor parameters are constants at the top of `mc.py`. `print.py` has its own copy of the UV pin.
- `mc.py`, `display.py` and `ui.py` are indented with spaces, `print.py` mostly with tabs.

## Testing
- There is no test suite. `mc.py` can run without a Pi if a fake `pigs` command is first in `PATH`; use `--pipe-path` and `--status-pipe` to keep it away from the default pipes.
- `M119` and `G4 P1` are safe commands for checking that `mc.py` responds.
- `print.py --dry-run` keeps UV off but still moves the motor.

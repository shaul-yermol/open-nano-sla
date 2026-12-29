#!/usr/bin/env python3

# This is a motor controller module for a robot using GPIO pins to control motors.
import subprocess
import time
import argparse
import re
import os
import sys
import queue
import threading
from dataclasses import dataclass
from typing import Optional
from threading import Lock
import logging
import logging.handlers
import errno
import select
import signal
import socket
import stat
import struct

# Configure logging with syslog
def setup_logging(log_level='INFO', use_syslog=True):
    """Setup logging configuration with syslog support"""
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    
    # Get root logger and set level
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    
    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    if use_syslog:
        # Create syslog handler
        try:
            syslog_handler = logging.handlers.SysLogHandler(address='/dev/log')
            # Set format for syslog (no timestamp needed, syslog adds it)
            syslog_formatter = logging.Formatter(
                fmt='mc.py[%(process)d]: %(name)s - %(levelname)s - %(message)s'
            )
            syslog_handler.setFormatter(syslog_formatter)
            root_logger.addHandler(syslog_handler)
        except Exception as e:
            # Fallback to console if syslog fails
            print(f"Warning: Could not connect to syslog, using console: {e}")
            use_syslog = False
    
    if not use_syslog:
        # Create console handler as fallback
        console_handler = logging.StreamHandler(sys.stdout)
        console_formatter = logging.Formatter(
            fmt='%(asctime)s - %(name)s - %(levelname)8s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)
        console_handler.setFormatter(console_formatter)
        root_logger.addHandler(console_handler)
    
    return logging.getLogger(__name__)

# Initialize logger (will be reconfigured in main if needed)
logger = setup_logging()

# Helper functions for pigpio pigs interface
def pigs_cmd(*args):
    """Execute a pigs command and return the output"""
    try:
        result = subprocess.run(['pigs'] + list(map(str, args)), 
                              capture_output=True, text=True, check=True)
        outVal = result.stdout.strip()
        logger.debug(f"pigs command output: {' '.join(map(str, args))} -> {outVal}")
        return outVal
    except subprocess.CalledProcessError as e:
        logger.error(f"pigs command failed: {' '.join(map(str, args))}, error: {e.stderr}")
        return None
    except Exception as e:
        logger.error(f"pigs command exception: {e}")
        return None

def gpio_write(pin, value):
    """Write to a GPIO pin using pigs (w command)"""
    return pigs_cmd('w', pin, 1 if value else 0)

def gpio_read(pin):
    """Read from a GPIO pin using pigs (r command)"""
    result = pigs_cmd('r', pin)
    return int(result) if result is not None else None

def gpio_mode(pin, mode):
    """Set GPIO pin mode using pigs (m command)
    mode: 'r' for read/input, 'w' for write/output
    """
    return pigs_cmd('m', pin, mode)

# Define GPIO pins for motor control (BCM numbering)
MOTOR_DIR_PIN = 22
MOTOR_STP_PIN = 23
MOTOR_EN_PIN = 24

# Define endstop pins (BCM numbering)
TOP_ENDSTOP_PIN = 25
BOTTOM_ENDSTOP_PIN = 13

#Define GPIO pins for UV light control (BCM numbering)
UV_LIGHT_PIN = 26

# Emergency stop button, STOP connector on the shield (BCM numbering).
# Normally open, to GND: low = pressed. The shield pulls the pin up.
EMERGENCY_STOP_PIN = 27

# Define directions
directions = ["u", "d"]

#define physical parameters
revolution_mm = 2.0                         # 2mm per revolution
microstepping = 32.0                         # 1/32 microstepping
full_steps_per_rev = 200.0 * microstepping  # Full steps per revolution for the stepper motor
default_speed = 2000                        # Default speed in microseconds between steps (adjust as needed)

# Initialize GPIO pins using pigs
def init_gpio():
    """Initialize GPIO pins for motor control, endstops, and UV light"""
    logger.info("Initializing GPIO pins with pigpio...")
    
    # Set motor control pins as outputs
    gpio_mode(MOTOR_DIR_PIN, 'w')
    gpio_mode(MOTOR_STP_PIN, 'w')
    gpio_mode(MOTOR_EN_PIN, 'w')
    
    # Set endstop pins as inputs with pull-up
    gpio_mode(TOP_ENDSTOP_PIN, 'r')
    gpio_mode(BOTTOM_ENDSTOP_PIN, 'r')
    pigs_cmd('pud', TOP_ENDSTOP_PIN, 'd')     # Set pull-up
    pigs_cmd('pud', BOTTOM_ENDSTOP_PIN, 'd')  # Set pull-up
    
    # Set UV light pin as output
    gpio_mode(UV_LIGHT_PIN, 'w')
    
    # Initialize pin states
    gpio_write(MOTOR_DIR_PIN, 0)  # Direction low
    gpio_write(MOTOR_STP_PIN, 0)  # Step low
    gpio_write(MOTOR_EN_PIN, 1)   # Motor disabled (active low)
    gpio_write(UV_LIGHT_PIN, 0)   # UV light off
    
    logger.info("GPIO initialization complete")

# Turns UV off if the M5 that should follow "M3 P<ms>" never arrives
g_uv_timer = None
g_uv_lock = threading.Lock()

def write_uv_pin(on, attempts=3):
    """Set the UV pin and read it back. Returns False if it can't be confirmed."""
    for _ in range(attempts):
        if gpio_write(UV_LIGHT_PIN, on) is not None and gpio_read(UV_LIGHT_PIN) == int(on):
            return True
        time.sleep(0.05)
    logger.critical(f"UV light could not be confirmed {'ON' if on else 'OFF'}")
    return False

def cancel_uv_timer():
    """Stop the automatic UV off. Call with g_uv_lock held."""
    global g_uv_timer
    if g_uv_timer is not None:
        g_uv_timer.cancel()
        g_uv_timer = None

def start_uv_timer(seconds):
    """Turn UV off after the given time. Call with g_uv_lock held."""
    global g_uv_timer
    cancel_uv_timer()
    g_uv_timer = threading.Timer(seconds, uv_timer_expired)
    g_uv_timer.daemon = True
    g_uv_timer.start()

def switch_uv_off():
    """Turn UV off; if that fails, retry every second. Call with g_uv_lock held."""
    cancel_uv_timer()
    if write_uv_pin(False):
        return True
    start_uv_timer(1.0)
    return False

def uv_on(max_seconds=None):
    """Turn UV on, for at most max_seconds if given"""
    with g_uv_lock:
        cancel_uv_timer()
        if not write_uv_pin(True):
            switch_uv_off()
            return False
        if max_seconds is not None:
            start_uv_timer(max_seconds)
        return True

def uv_off():
    """Turn UV off"""
    with g_uv_lock:
        return switch_uv_off()

def uv_timer_expired():
    """Timer callback: UV was not turned off in time, or turning it off failed"""
    with g_uv_lock:
        if g_uv_timer is not threading.current_thread():
            return  # M5 or a new M3 arrived in the meantime
        logger.error("UV is still on after its time limit or a failed M5, turning it off")
        if switch_uv_off():
            logger.warning("UV light turned OFF by the timer")

# Data class for G-code commands
@dataclass
class GCodeCommand:
    line: str
    line_number: int
    timestamp: float

# Default pipe paths
DEFAULT_PIPES = ("/run/open-nano-sla/mcin", "/run/open-nano-sla/mcout")

# Seconds of silence after which a line without a newline counts as complete
UNTERMINATED_LINE_DELAY = 0.05

# Global variables
status_pipe_path = None
g_gcode_queue = queue.Queue()
g_stop_threads = threading.Event()
g_pause_execution = threading.Event()
g_immediate_stop = threading.Event()

# ── Emergency stop ──────────────────────────────────────────────────────
# A script inside pigpiod watches the button. Once pressed, it keeps the motor
# driver disabled and UV off, even if this program hangs. This program sees the
# stop within 0.1 s and rejects commands until M999.
# The button must stay pressed for 50 ms: 10 checks, 5 ms apart. Shorter contacts
# are ignored and counted in p1.
ESTOP_SCRIPT = (
    f"tag 10 r {EMERGENCY_STOP_PIN} jz 20 mils 2 jmp 10 "
    f"tag 20 ld v0 10 "
    f"tag 21 mils 5 r {EMERGENCY_STOP_PIN} jnz 22 dcr v0 jnz 21 jmp 25 "
    f"tag 22 inr p1 jmp 10 "
    f"tag 25 ld p0 1 "                                        # p0 = 1: stopped
    f"tag 30 w {UV_LIGHT_PIN} 0 w {MOTOR_EN_PIN} 1 mils 2 jmp 30"
)
UI_CONTROL_PIPE = "/run/open-nano-sla/uiin"

# Commands that work during an emergency stop
ESTOP_ALLOWED = ("M5", "M18", "M84", "M119", "M999")

PIGPIO_ADDRESS = ("localhost", 8888)
# Command numbers of the pigpiod socket interface
PI_CMD_PROCD = 39
PI_CMD_PROCS = 41
PI_CMD_PROCP = 45
PI_SCRIPT_RUNNING = 2
PI_MAX_SCRIPTS = 32

g_estop_script_id = None
g_estop_glitches = 0
g_estop_lock = threading.Lock()
g_exposure_interrupted = threading.Event()

def pigpio_request(sock, command, p1=0, p2=0):
    """Send one request to pigpiod. Returns (result, extra bytes)."""
    sock.sendall(struct.pack("<4I", command, p1, p2, 0))
    reply = sock.recv(16, socket.MSG_WAITALL)
    if len(reply) != 16:
        raise OSError("pigpiod closed the connection")
    result = struct.unpack("<3Ii", reply)[3]
    extra = b""
    if command == PI_CMD_PROCP and result > 0:
        extra = sock.recv(result, socket.MSG_WAITALL)
    return result, extra

def wait_for_pigpiod(timeout=30):
    """Wait until pigpiod accepts connections. It starts at the same time as we do."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            socket.create_connection(PIGPIO_ADDRESS, 2).close()
            return True
        except OSError:
            time.sleep(0.2)
    return False

def delete_old_scripts():
    """Stop all pigpiod scripts. A crashed mc.py can leave a motor move running."""
    with socket.create_connection(PIGPIO_ADDRESS, 2) as sock:
        for script_id in range(PI_MAX_SCRIPTS):
            pigpio_request(sock, PI_CMD_PROCS, script_id)
            pigpio_request(sock, PI_CMD_PROCD, script_id)

def read_estop_state(sock):
    """Return True if stopped. Raises OSError if the script isn't running."""
    global g_estop_glitches
    _, extra = pigpio_request(sock, PI_CMD_PROCP, g_estop_script_id)
    if len(extra) < 12:
        raise OSError("emergency stop script not found")
    status, stopped, glitches = struct.unpack_from("<3i", extra)
    if status != PI_SCRIPT_RUNNING:
        raise OSError(f"emergency stop script not running, status {status}")
    if glitches > g_estop_glitches:
        logger.warning(f"Emergency stop: ignored a contact shorter than 50 ms ({glitches} since the last reset)")
    g_estop_glitches = glitches
    return stopped == 1

def start_estop_script():
    """Start watching the button. Returns False on failure."""
    global g_estop_script_id
    pigs_cmd('m', EMERGENCY_STOP_PIN, 'r')
    pigs_cmd('pud', EMERGENCY_STOP_PIN, 'u')
    script_id = pigs_cmd('proc', *ESTOP_SCRIPT.split())
    if script_id is None:
        return False
    time.sleep(0.05)  # pigpiod prepares the script in the background
    if pigs_cmd('procr', script_id, 0) is None:
        return False
    time.sleep(0.05)
    g_estop_script_id = int(script_id)
    try:
        with socket.create_connection(PIGPIO_ADDRESS, 2) as sock:
            read_estop_state(sock)
        return True
    except OSError as e:
        logger.critical(f"Emergency stop is not working: {e}")
        return False

def notify_ui_of_estop():
    """Tell display.py, if it is running"""
    try:
        fd = os.open(UI_CONTROL_PIPE, os.O_WRONLY | os.O_NONBLOCK)
        try:
            if stat.S_ISFIFO(os.fstat(fd).st_mode):
                os.write(fd, b"ESTOP\n")
        finally:
            os.close(fd)
    except OSError as e:
        logger.debug(f"UI not notified: {e}")

def monitor_estop():
    """Thread: follow the emergency stop script"""
    last_notification = 0
    try:
        with socket.create_connection(PIGPIO_ADDRESS, 2) as sock:
            while not g_stop_threads.is_set():
                with g_estop_lock:
                    if read_estop_state(sock) and not g_immediate_stop.is_set():
                        if g_uv_timer is not None:
                            g_exposure_interrupted.set()
                        g_immediate_stop.set()
                        logger.critical("EMERGENCY STOP pressed. Release it and send M999 to reset")
                # Repeat, so that a restarted UI also shows it
                if g_immediate_stop.is_set() and time.time() - last_notification >= 1:
                    notify_ui_of_estop()
                    last_notification = time.time()
                time.sleep(0.05)
    except OSError as e:
        # Without the button nothing may move. supervisor restarts us.
        g_immediate_stop.set()
        logger.critical(f"Emergency stop is not working, shutting down: {e}")
        g_stop_threads.set()

def reset_estop():
    """M999: accept commands again. Returns False while the button is pressed."""
    with g_estop_lock:
        if not g_immediate_stop.is_set():
            return True
        if gpio_read(EMERGENCY_STOP_PIN) != 1:
            logger.error("M999: the emergency stop button is still pressed")
            return False
        pigs_cmd('procs', g_estop_script_id)
        pigs_cmd('procd', g_estop_script_id)
        if not start_estop_script():
            return False
        g_immediate_stop.clear()
        logger.warning("Emergency stop reset. The Z position may be wrong: remove the part from the plate, then home")
        return True

def init_status_pipe(pipe_path):
    """Initialize the status output pipe"""
    global status_pipe_path
    logger.info(f"Initializing status output pipe: {pipe_path}")
    if pipe_path:
        try:
            # Create the named pipe if it doesn't exist
            if not create_named_pipe(pipe_path):
                status_pipe_path = None
                return False
            status_pipe_path = pipe_path
            return True
        except Exception as e:
            logger.warning(f"Failed to initialize status pipe {pipe_path}: {e}")
            status_pipe_path = None
            return False
    return False

def write_status(message):
    """Write status message to output pipe if available"""
    global status_pipe_path
    if status_pipe_path:
        # The pipe can be deleted while we run
        if not is_fifo(status_pipe_path):
            logger.warning(f"Status pipe {status_pipe_path} is missing, recreating it")
            if not create_named_pipe(status_pipe_path):
                return
        try:
            fd = os.open(status_pipe_path, os.O_RDWR)
            try:
                logger.debug(f"Writing to status pipe: {message}")
                os.write(fd, f"{message}\n".encode())
                # Give the reader time to open the pipe: closing it with no
                # reader discards the message
                time.sleep(0.1)
            finally:
                os.close(fd)
        except Exception as e:
            logger.warning(f"Failed to write to status pipe: {e}")

def parse_gcode(gcode_line):
    """Parse a G-code line and extract command and parameters"""
    # Remove whitespace and convert to uppercase
    gcode_line = gcode_line.strip().upper()
    
    # Extract command (G0, G1, etc.)
    command_match = re.match(r'^([GM]\d+)', gcode_line)
    if not command_match:
        return None, {}
    
    command = command_match.group(1)
    
    # Extract parameters (X, Y, Z, F, etc.)
    params_line = gcode_line[len(command):].strip()
    params = {}
    param_pattern = r'([A-Z])(-?\d*\.?\d+)'
    matches = re.findall(param_pattern, params_line)

    for param, value in matches:
        try:
            # Try to convert to float, fallback to int if no decimal
            if '.' in value:
                params[param] = float(value)
            else:
                params[param] = int(value)
        except ValueError:
            params[param] = value
    
    return command, params

def execute_gcode(gcode_line, default_speed=default_speed):
    """Execute a G-code command"""
    command, params = parse_gcode(gcode_line)
    
    if not command:
        logger.error(f"Invalid G-code: {gcode_line}")
        write_status(f"EXEC:{gcode_line}")
        write_status("ERROR")
        return False
    
    logger.info(f"Executing G-code: {gcode_line}")
    logger.debug(f"Command: {command}, Parameters: {params}")
    write_status(f"EXEC:{gcode_line}")

    if g_immediate_stop.is_set() and command not in ESTOP_ALLOWED:
        logger.error(f"Rejected during the emergency stop: {gcode_line}")
        write_status("ERROR: EMERGENCY_STOP")
        return False

    success = False

    if 'F' in params:
        speed = params['F']
    else:
        speed = default_speed

    # Extract Z parameter for vertical movement
    if 'Z' in params:
        z_pos = params['Z']
    else:
        z_pos = None

    if command in ['G0', 'G1']:  # Linear move (rapid or controlled)
        if z_pos is not None:
            
            # Convert Z position to steps (assuming current position is 0)
            # For now, we'll treat Z as relative movement in mm
            z_mm = float(z_pos)
            z_steps = round(abs(z_mm) * (full_steps_per_rev / revolution_mm))
            logger.debug(f"Z movement: {z_mm}mm -> {z_steps} steps at full_steps_per_rev {full_steps_per_rev}, revolution_mm {revolution_mm}")
            # Determine direction
            direction = "u" if z_mm > 0 else "d"

            logger.info(f"Moving Z-axis: {z_mm}mm ({z_steps} steps) in direction '{direction}' at speed {speed}us")
            
            # Execute movement with endstop protection
            use_endstops=True if command == 'G0' else False  # Use endstops for rapid moves (G0), not for controlled moves (G1)

            steps_moved = move_motor(direction, z_steps, int(speed), use_endstops=use_endstops, disable_at_end=False)
            write_status(f"MOVE_COMPLETE:{direction}:{z_mm}mm:{steps_moved}steps")
            
            success = True
        else:
            logger.warning("No Z parameter found in G-code command")
            success = False
    
    elif command == 'G28' or command == 'G27':  # Home command or Park toolhead
        axis = params.get('Z', None)
        all_axis = params.get('X', None) is None and params.get('Y', None) is None

        if axis is not None or all_axis:  # G28 Z or G28 (home all)
            logger.info("Homing Z-axis...")
            if (command == 'G27'):
                direction = 'u'
            if (command == 'G28'):
                direction = 'd'
            logger.info(f"Homing direction: {direction}, speed: {speed}")
            home_motor(speed, direction)
            write_status(f"HOME_COMPLETE:{direction}")
            success = True
        else:
            logger.warning("G28: Only Z-axis homing supported")
            success = False
    
    elif command == 'M17':  # Enable motors
        logger.info("Enabling motor...")
        gpio_write(MOTOR_EN_PIN, 0)  # Active low
        write_status("MOTOR_ENABLED")
        success = True
    
    elif command == 'M18' or command == 'M84':  # Disable motors
        logger.info("Disabling motor...")
        gpio_write(MOTOR_EN_PIN, 1)  # Active low
        write_status("MOTOR_DISABLED")
        success = True

    elif command == 'G4':  # Dwell
        if 'P' in params:
            dwell_time = params['P'] / 1000.0  # Convert milliseconds to seconds
            logger.info(f"Dwelling for {dwell_time} seconds...")
            for i in range(int(dwell_time * 10)):
                if g_immediate_stop.is_set():
                    logger.warning("Immediate stop requested during dwell")
                    break
                time.sleep(0.1)
            success = True
        else:
            logger.error("G4: Missing P parameter for dwell time")
            success = False
    
    elif command == 'M3' or command == 'M4':  # UV light on
        max_ms = params.get('P')
        if max_ms is not None and max_ms <= 0:
            logger.error("M3: P (maximum time in ms) must be positive")
            success = False
        else:
            success = uv_on(None if max_ms is None else max_ms / 1000.0)
        if success:
            logger.info("UV light turned ON")
            write_status("UV_ON")

    elif command == 'M5':  # UV light off
        success = uv_off()
        if success:
            logger.info("UV light turned OFF")
            write_status("UV_OFF")
        if g_exposure_interrupted.is_set():
            # Once only: the print must not continue with a half-exposed layer
            g_exposure_interrupted.clear()
            logger.error("The emergency stop interrupted this exposure")
            success = False

    elif command == 'M999':  # Reset the emergency stop
        success = reset_estop()

    elif command == 'M119':  # Report endstop status
        top_state = "TRIGGERED" if top_triggered() else "OPEN"
        bottom_state = "TRIGGERED" if bottom_triggered() else "OPEN"
        logger.info(f"Top endstop (GPIO{TOP_ENDSTOP_PIN}): {top_state}")
        logger.info(f"Bottom endstop (GPIO{BOTTOM_ENDSTOP_PIN}): {bottom_state}")
        write_status(f"ENDSTOPS:TOP={top_state},BOTTOM={bottom_state}")
        success = True

    else:
        logger.error(f"Unsupported G-code command: {command}")
        write_status("ERROR: UNSUPPORTED_COMMAND")
        success = False
    
    if g_immediate_stop.is_set() and command not in ESTOP_ALLOWED:
        logger.error(f"Interrupted by the emergency stop: {gcode_line}")
        success = False

    # Report final execution status
    if success:
        write_status("OK")
    else:
        write_status("ERROR")
    
    return success


def top_triggered() -> bool:
    """Check if the top endstop is triggered"""
    # Active low: triggered when the pin reads low (0)
    value = gpio_read(TOP_ENDSTOP_PIN)
    return value == 0 if value is not None else False

def bottom_triggered() -> bool:
    """Check if the bottom endstop is triggered"""
    # Active low: triggered when the pin reads low (0)
    value = gpio_read(BOTTOM_ENDSTOP_PIN)
    return value == 0 if value is not None else False

def check_endstops():
    """Check and print current endstop states"""
    top_state = "TRIGGERED" if top_triggered() else "OPEN"
    bottom_state = "TRIGGERED" if bottom_triggered() else "OPEN"
    logger.info(f"Top endstop (GPIO{TOP_ENDSTOP_PIN}): {top_state}")
    logger.info(f"Bottom endstop (GPIO{BOTTOM_ENDSTOP_PIN}): {bottom_state}")
    return top_triggered(), bottom_triggered()

def home_motor(speed=default_speed, direction="d"):

    disable_at_end = True

    """Home the motor by moving to bottom endstop"""
    logger.info(f"Homing motor to {direction} endstop...")
    steps_moved = move_motor(direction, 999999, speed, disable_at_end)  # Move until endstop
    logger.info(f"Motor homed to {direction} endstop after {steps_moved} steps.")

    slow_speed = speed * 1

    # Move up a bit in opposite direction to avoid constant endstop triggering
    if direction == "d":
        steps_moved = move_motor("u", int(full_steps_per_rev), slow_speed, disable_at_end)
    else:
        steps_moved = move_motor("d", int(full_steps_per_rev), slow_speed, disable_at_end)

    time.sleep(0.25)
    # Move slowly again to re-engage endstop
    steps_moved = move_motor(direction, int(1.1 * full_steps_per_rev), slow_speed, disable_at_end)

    time.sleep(0.25)

    if direction == "d":
        steps_moved = move_motor("u", int(full_steps_per_rev), slow_speed, disable_at_end)
    else:
        steps_moved = move_motor("d", int(full_steps_per_rev), slow_speed, disable_at_end)

    time.sleep(0.25)
    # Move slowly again to re-engage endstop
    steps_moved = move_motor(direction, int(1.1 * full_steps_per_rev), slow_speed, disable_at_end)

    time.sleep(0.25)

    logger.info(f"Homing complete. Motor position is now at {direction} endstop.")
    return steps_moved

def move_motor(direction, steps, speed, use_endstops, disable_at_end=False):

    if g_immediate_stop.is_set():
        return 0

    _top_triggered = top_triggered()
    _bottom_triggered = bottom_triggered()

    steps_moved = 0

    # Set motor direction
    if direction == "u":
        gpio_write(MOTOR_DIR_PIN, 0)
        endstop = TOP_ENDSTOP_PIN
    else:
        gpio_write(MOTOR_DIR_PIN, 1)
        endstop = BOTTOM_ENDSTOP_PIN

    # Enable motor (active low)
    gpio_write(MOTOR_EN_PIN, 0)

    end_stop_command=f"r {endstop} jnz 321 " if use_endstops else ""
    proc_command = f"proc tag 123 w {MOTOR_STP_PIN} 1 mics {round(speed/microstepping)} w {MOTOR_STP_PIN} 0 mics {round(speed/microstepping)} {end_stop_command} dcr p0 jnz 123 tag 321"
    proc_id = pigs_cmd(proc_command)
    pigs_cmd('procr', proc_id, steps)  # Run procedure

    while True:
        time.sleep(0.1)  # Sleep briefly to avoid busy waiting
        procp = pigs_cmd('procp', proc_id).split()  # Check procedure status
        if g_immediate_stop.is_set():
            logger.warning("Immediate stop requested")
            pigs_cmd('procs', proc_id)  # Stop procedure
            break        
        if len(procp) < 11:
            logger.error("Failed to get procedure status")
            break
        status = procp[0]
        steps_remaining = int(procp[1])
        logger.debug(f"Procedure status: {status}, steps remaining: {steps_remaining}")
        if status != '2':
            steps_moved = steps - steps_remaining
            logger.debug(f"Steps moved so far: {steps_moved}")
            break

    pigs_cmd('procd', proc_id)  # Delete procedure

    # Disable motor (active low)
    if disable_at_end:
        gpio_write(MOTOR_EN_PIN, 1)
    
    if steps_moved == steps:
        logger.info(f"Moved {direction} for {steps} steps at speed {speed}us")
    else:
        logger.info(f"Movement stopped early at {steps_moved}/{steps} steps due to endstop")
    
    return steps_moved

def is_fifo(path):
    """Return True if path exists and is a named pipe.

    A plain file can appear in place of a deleted pipe, because
    open(path, 'w') in another process creates one.
    """
    try:
        return stat.S_ISFIFO(os.stat(path).st_mode)
    except OSError:
        return False

def is_same_file(fd, path):
    """Return True if the open descriptor fd still refers to path"""
    try:
        return os.path.samestat(os.fstat(fd), os.stat(path))
    except OSError:
        return False

def create_named_pipe(pipe_path="/run/open-nano-sla/mcin"):
    """Make sure pipe_path is a named pipe, creating it if needed.

    A plain file is replaced only at the default pipe paths, where a shell
    redirect can create one by accident. Any other file is left alone.
    """
    if is_fifo(pipe_path):
        return True
    try:
        if os.path.lexists(pipe_path):
            if pipe_path not in DEFAULT_PIPES or not os.path.isfile(pipe_path):
                logger.error(f"{pipe_path} exists and is not a named pipe, refusing to replace it")
                return False
            logger.warning(f"Replacing plain file {pipe_path} with a named pipe")
            os.unlink(pipe_path)

        os.mkfifo(pipe_path)
        # Set permissions so other processes can write to it
        os.chmod(pipe_path, 0o666)
        logger.info(f"Created named pipe: {pipe_path}")
        return True
    except OSError as e:
        logger.error(f"Error creating named pipe {pipe_path}: {e}")
        return False

def acquire_instance_lock():
    """Return a lock object, or None if another mc.py is running.

    An abstract socket leaves no file behind for a /tmp cleanup to delete, and
    the kernel releases it when the process ends.
    """
    lock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        lock.bind("\0open-nano-sla-mc")
        return lock
    except OSError as e:
        lock.close()
        if e.errno != errno.EADDRINUSE:
            raise
        return None

def split_commands(line):
    """Split a line into single commands.

    Writes without a newline can arrive joined ("M3M5"). Running only the
    first command could leave the UV light on.
    """
    code = line.split(';', 1)[0].strip()
    starts = [m.start() for m in re.finditer(r'(?<![A-Za-z])[GMgm]\d+', code)]
    if len(starts) < 2 or starts[0] != 0:
        return [line]
    return [code[i:j].strip() for i, j in zip(starts, starts[1:] + [None])]

def queue_gcode_line(line, line_number):
    """Queue the commands of one line. Returns the next line number."""
    line = line.strip()
    if not line or line.startswith(';') or line.startswith('#'):
        return line_number

    for command in split_commands(line):
        logger.info(f"Received G-code[{line_number}]: {command}")
        g_gcode_queue.put(GCodeCommand(
            line=command,
            line_number=line_number,
            timestamp=time.time()
        ))
        line_number += 1
    return line_number

def read_stray_file(path):
    """Return the lines of a plain file written in place of a deleted pipe"""
    if path not in DEFAULT_PIPES or not os.path.isfile(path):
        return []
    with open(path, errors="replace") as f:
        return f.read().splitlines()

def read_leftover(fd):
    """Return what is still unread in a pipe that was deleted"""
    try:
        return os.read(fd, 65536)
    except BlockingIOError:
        return b""

def read_gcode_from_pipe(pipe_path="/run/open-nano-sla/mcin"):
    """Read G-code commands from named pipe and add them to the queue.

    The pipe stays open between commands, so no line of a multi-line write is
    lost. It is checked at least once a second and recreated if it was deleted.
    """
    logger.info(f"Reading G-code from named pipe: {pipe_path}")

    line_number = 1
    fd = None
    pending = b""

    while not g_stop_threads.is_set():
        try:
            if fd is not None and not is_same_file(fd, pipe_path):
                logger.warning(f"Pipe {pipe_path} was deleted or replaced, reopening")
                pending += read_leftover(fd)
                os.close(fd)
                fd = None
                for line in pending.decode(errors="replace").splitlines():
                    line_number = queue_gcode_line(line, line_number)
                pending = b""

            if fd is None:
                stray_lines = read_stray_file(pipe_path)
                if not create_named_pipe(pipe_path):
                    time.sleep(1)
                    continue
                for line in stray_lines:
                    line_number = queue_gcode_line(line, line_number)
                # O_RDWR: opening doesn't block, and there is no end-of-file
                # each time a writer closes the pipe
                fd = os.open(pipe_path, os.O_RDWR | os.O_NONBLOCK)

            readable, _, _ = select.select(
                [fd], [], [], UNTERMINATED_LINE_DELAY if pending else 1.0)
            if readable:
                pending += os.read(fd, 4096)
                *lines, pending = pending.split(b"\n")
            else:
                # Nothing more is coming: accept a line sent without a newline
                lines, pending = [pending], b""

            for line in lines:
                line_number = queue_gcode_line(line.decode(errors="replace"), line_number)

        except OSError as e:
            logger.error(f"Error reading G-code from pipe {pipe_path}: {e}")
            time.sleep(1)

    if fd is not None:
        os.close(fd)

    logger.info("G-code pipe reader stopped.")

def process_gcode_queue(default_speed=default_speed):
    """Process G-code commands from the queue"""
    logger.info("Starting G-code queue processor...")
    
    while not g_stop_threads.is_set():
        try:
            # Get command from queue with timeout
            try:
                command = g_gcode_queue.get(timeout=1.0)
            except queue.Empty:
                continue
            
            logger.info(f"Processing G-code[{command.line_number}]: {command.line} (queue size: {g_gcode_queue.qsize()})")
            
            # Execute the G-code command
            success = execute_gcode(command.line, default_speed)
            
            if success:
                logger.info(f"✓ Line {command.line_number}: Command executed successfully")
            else:
                logger.error(f"✗ Line {command.line_number}: Command failed")

            logger.debug(f"Queue size after processing: {g_gcode_queue.qsize()}")

        except KeyboardInterrupt:
            logger.info("Stopping G-code queue processor...")
            break
        except Exception as e:
            logger.error(f"Error processing G-code command: {e}")
            # Still mark task as done to prevent queue from hanging
            try:
                g_gcode_queue.task_done()
            except ValueError:
                pass  # task_done() called too many times

    logger.info("G-code queue processor stopped.")

def get_queue_status():
    """Get current queue status"""
    return {
        'queue_size': g_gcode_queue.qsize(),
        'threads_stopped': g_stop_threads.is_set()
    }

def execute_gcode_from_pipe_with_queue(pipe_path="/run/open-nano-sla/mcin", default_speed=default_speed):
    """Start both pipe reader and queue processor threads"""
    logger.info("Starting G-code service with queue...")
    logger.info("Send G-code commands to the pipe using: echo 'G1 Z10' > /run/open-nano-sla/mcin")
    logger.info("Press Ctrl+C to stop the service")
    
    # Start reader thread
    reader_thread = threading.Thread(
        target=read_gcode_from_pipe,
        args=(pipe_path,),
        daemon=True
    )
    
    # Start processor thread  
    processor_thread = threading.Thread(
        target=process_gcode_queue,
        args=(default_speed,),
        daemon=True
    )
    
    try:
        reader_thread.start()
        processor_thread.start()
        
        logger.info("G-code service threads started")
        
        # Wait for threads to finish or keyboard interrupt
        while reader_thread.is_alive() or processor_thread.is_alive():
            time.sleep(0.1)
            
    except KeyboardInterrupt:
        logger.info("Shutting down G-code service...")
        g_stop_threads.set()
        
        # Wait for threads to finish
        reader_thread.join(timeout=2.0)
        processor_thread.join(timeout=2.0)
        
        logger.info("G-code service stopped.")

if __name__ == "__main__":
    # parser for command line arguments
    parser = argparse.ArgumentParser(description="Motor Controller with Endstop Support")
    parser.add_argument("-t", "--time", type=int, default=default_speed, help="Delay between steps (in microseconds)")
    parser.add_argument("--check", action="store_true", help="Check endstop status")
    parser.add_argument("--home", action="store_true", help="Home motor to bottom endstop")
    parser.add_argument("--unhome", action="store_true", help="Unhome motor by moving up a bit")
    parser.add_argument("--pipe", action="store_true", help="Create named pipe /run/open-nano-sla/mcin and read G-code commands from it (uses queue system)")
    parser.add_argument("--pipe-path", type=str, default="/run/open-nano-sla/mcin", help="Path for the named pipe (default: /run/open-nano-sla/mcin)")
    parser.add_argument("--status-pipe", type=str, default="/run/open-nano-sla/mcout", help="Path for the status output pipe (default: /run/open-nano-sla/mcout)")
    parser.add_argument("--log-level", type=str, default="INFO", 
                        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'],
                        help="Set the logging level (default: INFO)")
    parser.add_argument("--use-console", action="store_true", 
                        help="Use console logging instead of syslog")
    args = parser.parse_args()

    # Configure logging with the specified level (use syslog by default)
    use_syslog = not args.use_console
    logger = setup_logging(args.log_level, use_syslog)
    
    # Log startup information
    logger.info("=" * 50)
    logger.info("Motor Controller Starting Up")
    logger.info(f"Log level: {args.log_level}")
    logger.info(f"Logging to: {'syslog' if use_syslog else 'console'}")
    logger.info(f"Status pipe: {args.status_pipe}")
    if hasattr(args, 'pipe_path'):
        logger.info(f"Input pipe: {args.pipe_path}")
    logger.info("=" * 50)

    if not (args.check or args.home or args.unhome or args.pipe):
        parser.print_help()
        sys.exit(0)

    # Before touching the GPIO: init_gpio() turns UV and the motor off, which
    # would disturb a print run by another instance
    instance_lock = acquire_instance_lock()
    if instance_lock is None:
        message = "Another mc.py is running. Send it G-code instead, e.g. M119 for endstop status."
        logger.error(message)
        print(message, file=sys.stderr)
        sys.exit(1)

    # Initialize status output pipe
    if args.status_pipe and not init_status_pipe(args.status_pipe):
        print(f"Cannot use status pipe {args.status_pipe}", file=sys.stderr)
        sys.exit(1)

    # A plain file left at the input path is stale: never run old commands
    if args.pipe and not create_named_pipe(args.pipe_path):
        print(f"Cannot use input pipe {args.pipe_path}", file=sys.stderr)
        sys.exit(1)

    if not wait_for_pigpiod():
        logger.critical("pigpiod is not running")
        sys.exit(1)
    delete_old_scripts()
    init_gpio()
    if not start_estop_script():
        logger.critical("Cannot start the emergency stop, exiting")
        sys.exit(1)
    threading.Thread(target=monitor_estop, daemon=True).start()

    if args.check:
        check_endstops()
        write_status("OK")
    elif args.home:
        home_motor(args.time)
        write_status("OK") 
    elif args.unhome:
        home_motor(args.time, "u")
        write_status("OK")
    elif args.pipe:
        # Stop the same way on SIGTERM as on Ctrl+C
        signal.signal(signal.SIGTERM, signal.default_int_handler)
        try:
            execute_gcode_from_pipe_with_queue(args.pipe_path, args.time)
        except Exception as e:
            logger.error(f"Error running G-code service: {e}")
        finally:
            uv_off()
            # Clean up: remove the named pipes
            if is_fifo(args.pipe_path):
                os.unlink(args.pipe_path)
                logger.info(f"Removed named pipe: {args.pipe_path}")
            
            # Close status pipe
            # if status_pipe_path:
            #     status_pipe_path.close()

    # Final cleanup - close status pipe if still open
    # if status_pipe_path:
    #     status_pipe_path.close()
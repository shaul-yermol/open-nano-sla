#!/usr/bin/env python3
"""
Minimal interrupt test for the XPT2046 touch IRQ pin (GPIO3).

Prints every press/release event with a timestamp so you can see
exactly how many edges are firing and how far apart they are.

Usage:
    python3 int-test.py
"""

import time
from gpiozero import Button

IRQ_PIN = 3
btn = Button(IRQ_PIN)

press_count = 0
release_count = 0


def on_press():
    global press_count
    press_count += 1
    print(f"[{time.time():.3f}]  PRESS   #{press_count}")


def on_release():
    global release_count
    release_count += 1
    print(f"[{time.time():.3f}]  RELEASE #{release_count}")


btn.when_pressed = on_press
btn.when_released = on_release

print(f"Listening for interrupts on GPIO {IRQ_PIN}  (Ctrl+C to quit)")
print(f"Initial pin state: {'pressed' if btn.is_pressed else 'released'}\n")

try:
    while True:
        time.sleep(0.1)
except KeyboardInterrupt:
    print(f"\n\nTotal: {press_count} presses, {release_count} releases")

"""
test_one_reed.py — One AB224 reed switch on ESP32 (MicroPython)

Use in Thonny: open on the ESP32, set GPIO_PIN below, Run (F5).
Bring your magnet near the reed; serial should show OPEN vs CLOSED.

Wiring (same as main firmware default):
  - One reed contact → GPIO below
  - Other reed contact → GND
  - Firmware uses internal pull-up → when contacts close, pin reads LOW

If CLOSED/OPEN looks backwards, set ACTIVE_LOW = False.
"""

import machine
import time

# ─── Change this to the GPIO you wired (e.g. 32) ─────────────────────────
GPIO_PIN = 32

# When reed contacts are closed, pin is LOW → "closed" in the printout
ACTIVE_LOW = True

# How often to print (ms) even if state did not change (0 = only on change)
PRINT_EVERY_MS = 0


def is_closed(pin):
    v = pin.value()
    if ACTIVE_LOW:
        return v == 0
    return v == 1


def main():
    p = machine.Pin(GPIO_PIN, machine.Pin.IN, machine.Pin.PULL_UP)
    print("Single reed test  GPIO={}  ACTIVE_LOW={}".format(GPIO_PIN, ACTIVE_LOW))
    print("Wiring: reed between GPIO and GND. Magnet closes reed.\n")

    last = None
    last_print = time.ticks_ms()

    while True:
        closed = is_closed(p)
        now = time.ticks_ms()

        if closed != last:
            print("[CHANGE] {}".format("CLOSED (magnet / contact ON)" if closed else "OPEN"))
            last = closed
            last_print = now
        elif PRINT_EVERY_MS > 0 and time.ticks_diff(now, last_print) >= PRINT_EVERY_MS:
            print("[..] {}".format("CLOSED" if closed else "OPEN"))
            last_print = now

        time.sleep_ms(50)


if __name__ == "__main__":
    main()

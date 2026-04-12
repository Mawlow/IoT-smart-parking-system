"""
test_sensors_servos.py — Bench test (MicroPython / ESP32)

Run in Thonny on the target board, set BOARD, then Run (F5). No Wi‑Fi or Flask.

- 'A', 'B', 'C': slot reeds + exit HC-SR04 + 2 gate servos
- 'STREET': slot reeds + 4 slot servos (no exit ultrasonic)
"""

import machine
import time

BOARD = "A"

REED_ACTIVE_LOW = True
SAMPLES_PER_REED = 6
REED_SAMPLE_MS = 200
SENSOR_SAMPLES = 5
SAMPLE_DELAY_MS = 400
TIMEOUT_US = 30000
MIN_VALID_DISTANCE = 2
SERVO_OPEN_MS = 2000
SERVO_CLOSE_MS = 1000
PAUSE_BETWEEN_ITEMS_S = 1.2


def _pins_building():
    return {
        "reeds": [
            ("Slot 1", 32),
            ("Slot 2", 33),
            ("Slot 3", 27),
            ("Slot 4", 14),
        ],
        "exit_ultrasonic": ("Exit HC-SR04", 23, 34),
        "servos": [
            ("Entrance gate", 21),
            ("Exit gate", 22),
        ],
    }


def _pins_street():
    return {
        "reeds": [
            ("Slot 1", 32),
            ("Slot 2", 33),
            ("Slot 3", 27),
            ("Slot 4", 14),
        ],
        "servos": [
            ("Street slot 1 barrier", 21),
            ("Street slot 2 barrier", 22),
            ("Street slot 3 barrier", 17),
            ("Street slot 4 barrier", 16),
        ],
    }


def reed_active(pin_num):
    p = machine.Pin(pin_num, machine.Pin.IN, machine.Pin.PULL_UP)
    a = p.value() == 0 if REED_ACTIVE_LOW else p.value() == 1
    time.sleep_ms(15)
    b = p.value() == 0 if REED_ACTIVE_LOW else p.value() == 1
    return a == b and a


def measure_cm(trig_pin, echo_pin):
    trig = machine.Pin(trig_pin, machine.Pin.OUT)
    echo = machine.Pin(echo_pin, machine.Pin.IN)
    trig.value(0)
    time.sleep_us(2)
    trig.value(1)
    time.sleep_us(10)
    trig.value(0)

    t0 = time.ticks_us()
    while echo.value() == 0:
        if time.ticks_diff(time.ticks_us(), t0) > TIMEOUT_US:
            return 999.0
    start = time.ticks_us()
    while echo.value() == 1:
        if time.ticks_diff(time.ticks_us(), start) > TIMEOUT_US:
            return 999.0
    elapsed = time.ticks_diff(time.ticks_us(), start)
    return round((elapsed * 0.0343) / 2, 1)


def classify_distance(cm):
    if cm >= 900:
        return "TIMEOUT / no echo"
    if cm < MIN_VALID_DISTANCE:
        return "noise / too close"
    if cm < 400:
        return "object in range"
    return "far / empty"


def test_reeds(reed_list):
    print("\n" + "=" * 50)
    print("REED SWITCHES (AB224)")
    print("=" * 50)
    total = len(reed_list)
    for idx, (name, pin) in enumerate(reed_list, start=1):
        print("\n[{:02d}/{}] {}  GPIO={}".format(idx, total, name, pin))
        for s in range(SAMPLES_PER_REED):
            on = reed_active(pin)
            print("  sample {}: {}".format(s + 1, "CLOSED / active" if on else "open"))
            time.sleep_ms(REED_SAMPLE_MS)
        print("  --- next in {}s ---".format(PAUSE_BETWEEN_ITEMS_S))
        time.sleep(PAUSE_BETWEEN_ITEMS_S)


def test_exit_ultrasonic(name, trig_pin, echo_pin):
    print("\n" + "=" * 50)
    print("EXIT HC-SR04  TRIG={}  ECHO={}".format(trig_pin, echo_pin))
    print("=" * 50)
    print("Move hand / board in front of sensor.\n")
    for s in range(SENSOR_SAMPLES):
        d = measure_cm(trig_pin, echo_pin)
        note = classify_distance(d)
        print("  sample {}: {:>6} cm  ({})".format(s + 1, d, note))
        time.sleep_ms(SAMPLE_DELAY_MS)


class ServoTest:
    def __init__(self, pin, freq=50):
        self.pwm = machine.PWM(machine.Pin(pin))
        self.pwm.freq(freq)
        self.freq = freq

    def _pulse(self, pulse_us):
        period_us = int(1000000 / self.freq)
        duty_u16 = int(pulse_us * 65535 / period_us)
        if hasattr(self.pwm, "duty_u16"):
            self.pwm.duty_u16(duty_u16)
        else:
            self.pwm.duty(int(duty_u16 * 1023 / 65535))

    def angle(self, deg):
        pmin, pmax = 500, 2500
        self._pulse(int(pmin + (deg / 180.0) * (pmax - pmin)))

    def deinit(self):
        try:
            self.pwm.deinit()
        except Exception:
            pass


def test_servos(servo_list):
    print("\n" + "=" * 50)
    print("SERVOS (close -> open -> close)")
    print("=" * 50)
    total = len(servo_list)
    for idx, (name, pin) in enumerate(servo_list, start=1):
        print("\n[{:02d}/{}] {}  GPIO={}".format(idx, total, name, pin))
        s = ServoTest(pin)
        try:
            print("  -> close")
            s.angle(0)
            time.sleep_ms(SERVO_CLOSE_MS)
            print("  -> open")
            s.angle(90)
            time.sleep_ms(SERVO_OPEN_MS)
            print("  -> close")
            s.angle(0)
            time.sleep_ms(SERVO_CLOSE_MS)
        finally:
            s.deinit()
        print("  PWM released")
        time.sleep(PAUSE_BETWEEN_ITEMS_S)


def main():
    b = BOARD.strip().upper()
    if b == "STREET":
        cfg = _pins_street()
    elif b in ("A", "B", "C"):
        cfg = _pins_building()
    else:
        print("Set BOARD to 'A', 'B', 'C', or 'STREET'")
        return

    print("\n" + "#" * 50)
    print("#  HARDWARE TEST  |  BOARD = {}".format(b))
    print("#" * 50)

    test_reeds(cfg["reeds"])
    if "exit_ultrasonic" in cfg:
        n, t, e = cfg["exit_ultrasonic"]
        test_exit_ultrasonic(n, t, e)
        time.sleep(PAUSE_BETWEEN_ITEMS_S)
    test_servos(cfg["servos"])

    print("\n" + "=" * 50)
    print("ALL TESTS FINISHED")
    print("=" * 50)


if __name__ == "__main__":
    main()

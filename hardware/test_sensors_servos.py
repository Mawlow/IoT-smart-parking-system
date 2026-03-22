"""
test_sensors_servos.py — Bench test for HC-SR04 + SG90 (MicroPython / ESP32)

Run in Thonny: open this file on the ESP32 and press Run (F5), or save as
main.py temporarily while testing (keep a backup of real main.py).

Set UNIT below to match which board you are testing (1 or 2).
Pins must match hardware/esp32_unit1/main.py and esp32_unit2/main.py.
"""

import machine
import time

# ─── Which ESP32 board is this? ───────────────────────────────────────────
UNIT = 1  # 1 = Building A+B  |  2 = Building C + Street

# ─── Test timing ──────────────────────────────────────────────────────────
SENSOR_SAMPLES = 5       # readings per sensor
SAMPLE_DELAY_MS = 400
SERVO_OPEN_MS = 2000       # hold at "open" angle
SERVO_CLOSE_MS = 1000    # hold at "close" angle
PAUSE_BETWEEN_ITEMS_S = 1.5

# Same logic as main firmware (ignore 0 / noise)
MIN_VALID_DISTANCE = 2  # cm
TIMEOUT_US = 30000


# ─── Pin maps (keep in sync with main.py) ─────────────────────────────────
def _pins_unit1():
    return {
        "sensors": [
            ("BLDG_A Slot 1", 2, 36),
            ("BLDG_A Slot 2", 5, 17),
            ("BLDG_A Slot 3", 16, 19),
            ("BLDG_A Slot 4", 18, 12),
            ("BLDG_A Exit", 23, 34),
            ("BLDG_B Slot 1", 13, 27),
            ("BLDG_B Slot 2", 14, 25),
            ("BLDG_B Slot 3", 15, 32),
            ("BLDG_B Slot 4", 26, 35),
            ("BLDG_B Exit", 33, 39),
        ],
        "servos": [
            ("BLDG_A Entrance", 21),
            ("BLDG_A Exit", 22),
            ("BLDG_B Entrance", 4),
            ("BLDG_B Exit", 0),
        ],
    }


def _pins_unit2():
    return {
        "sensors": [
            ("BLDG_C Slot 1", 2, 36),
            ("BLDG_C Slot 2", 5, 39),
            ("BLDG_C Slot 3", 16, 19),
            ("BLDG_C Slot 4", 18, 12),
            ("BLDG_C Exit", 23, 34),
            ("STREET Slot 1", 13, 27),
            ("STREET Slot 2", 14, 25),
            ("STREET Slot 3", 15, 32),
            ("STREET Slot 4", 26, 35),
        ],
        "servos": [
            ("BLDG_C Entrance", 33),
            ("BLDG_C Exit", 0),
            ("STREET Slot 1", 4),
            ("STREET Slot 2", 17),
            ("STREET Slot 3", 21),
            ("STREET Slot 4", 22),
        ],
    }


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


def classify_distance(cm):
    if cm >= 900:
        return "TIMEOUT / no echo"
    if cm < MIN_VALID_DISTANCE:
        return "noise / too close / wiring?"
    if cm < 400:
        return "object in range"
    return "far / empty"


def test_sensors(sensor_list):
    print("\n" + "=" * 50)
    print("ULTRASONIC SENSORS (one by one)")
    print("=" * 50)
    total = len(sensor_list)
    for idx, (name, t, e) in enumerate(sensor_list, start=1):
        print("\n[{:02d}/{}] {}  TRIG={} ECHO={}".format(idx, total, name, t, e))
        for s in range(SENSOR_SAMPLES):
            d = measure_cm(t, e)
            note = classify_distance(d)
            print("  sample {}: {:>6} cm  ({})".format(s + 1, d, note))
            time.sleep_ms(SAMPLE_DELAY_MS)
        print("  --- next sensor in {}s ---".format(PAUSE_BETWEEN_ITEMS_S))
        time.sleep(PAUSE_BETWEEN_ITEMS_S)


def test_servos(servo_list):
    print("\n" + "=" * 50)
    print("SERVOS (one by one: close -> open -> close)")
    print("=" * 50)
    total = len(servo_list)
    for idx, (name, pin) in enumerate(servo_list, start=1):
        print("\n[{:02d}/{}] {}  GPIO={}".format(idx, total, name, pin))
        s = ServoTest(pin)
        try:
            print("  -> CLOSE (0 deg)")
            s.angle(0)
            time.sleep_ms(SERVO_CLOSE_MS)
            print("  -> OPEN (90 deg)")
            s.angle(90)
            time.sleep_ms(SERVO_OPEN_MS)
            print("  -> CLOSE (0 deg)")
            s.angle(0)
            time.sleep_ms(SERVO_CLOSE_MS)
        finally:
            s.deinit()
        print("  PWM released on GPIO {}".format(pin))
        print("  --- next servo in {}s ---".format(PAUSE_BETWEEN_ITEMS_S))
        time.sleep(PAUSE_BETWEEN_ITEMS_S)


def main():
    cfg = _pins_unit1() if UNIT == 1 else _pins_unit2()
    sensors = cfg["sensors"]
    servos = cfg["servos"]

    print("\n" + "#" * 50)
    print("#  ESP32 HARDWARE TEST  |  UNIT = {}".format(UNIT))
    print("#  Sensors: {}  |  Servos: {}".format(len(sensors), len(servos)))
    print("#" * 50)

    test_sensors(sensors)
    test_servos(servos)

    print("\n" + "=" * 50)
    print("ALL TESTS FINISHED")
    print("=" * 50)


if __name__ == "__main__":
    main()

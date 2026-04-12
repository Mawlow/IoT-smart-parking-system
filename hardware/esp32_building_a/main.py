"""
main.py — ESP32 Building A only

Slots: AB224 reed switches (active LOW = closed).
Exit lane: HC-SR04 ultrasonic (same logic as legacy building firmware).
Gates: SG90 on entrance + exit PWM pins.
"""

import machine
import time
import urequests
import ujson
import _thread
import usocket

# ─── Configuration ──────────────────────────────────────────────────────
SERVER_URL = "http://192.168.1.1:5000"  # Flask PC — set to your LAN IPv4
DEVICE_ID = 1
ESTABLISHMENT_ID = 1
POLL_INTERVAL = 0.35
HTTP_DEVICE_LABEL = "ESP32_BLDG_A"

REED_ACTIVE_LOW = True
REED_PINS_SLOTS = {1: 32, 2: 33, 3: 27, 4: 14}

# Exit lane — HC-SR04 (use voltage divider on Echo → 3.3 V safe GPIO)
EXIT_US_TRIG = 23
EXIT_US_ECHO = 34

SERVO_ENTRANCE = 21
SERVO_EXIT = 22

SENSOR_ID_MAP = {
    1: "BLDG_A_SENS_1",
    2: "BLDG_A_SENS_2",
    3: "BLDG_A_SENS_3",
    4: "BLDG_A_SENS_4",
}

EXIT_COOLDOWN_MS = 30000
MIN_VALID_DISTANCE = 2   # cm — below this treated as noise
DETECTION_THRESHOLD = 10  # cm — object in exit beam


class ReedSwitch:
    def __init__(self, pin_num):
        self.pin = machine.Pin(pin_num, machine.Pin.IN, machine.Pin.PULL_UP)

    def is_active(self):
        v = self.pin.value()
        if REED_ACTIVE_LOW:
            return v == 0
        return v == 1


class UltrasonicSensor:
    def __init__(self, trig_pin, echo_pin):
        self.trig = machine.Pin(trig_pin, machine.Pin.OUT)
        self.echo = machine.Pin(echo_pin, machine.Pin.IN)
        self.trig.value(0)

    def measure_distance(self):
        self.trig.value(0)
        time.sleep_us(2)
        self.trig.value(1)
        time.sleep_us(10)
        self.trig.value(0)

        timeout = time.ticks_us()
        while self.echo.value() == 0:
            if time.ticks_diff(time.ticks_us(), timeout) > 30000:
                return 999

        start = time.ticks_us()
        while self.echo.value() == 1:
            if time.ticks_diff(time.ticks_us(), start) > 30000:
                return 999

        elapsed = time.ticks_diff(time.ticks_us(), start)
        return round((elapsed * 0.0343) / 2, 1)


class ServoDirect:
    def __init__(self, pin, freq=50):
        self.freq = freq
        self.pwm = machine.PWM(machine.Pin(pin))
        self.pwm.freq(freq)
        self.close_barrier()

    def _set_pulse_us(self, pulse_us):
        period_us = int(1000000 / self.freq)
        duty_u16 = int(pulse_us * 65535 / period_us)
        if hasattr(self.pwm, "duty_u16"):
            self.pwm.duty_u16(duty_u16)
        else:
            self.pwm.duty(int(duty_u16 * 1023 / 65535))

    def set_angle(self, angle):
        pulse_min = 500
        pulse_max = 2500
        pulse_us = pulse_min + (angle / 180) * (pulse_max - pulse_min)
        self._set_pulse_us(int(pulse_us))

    def open_barrier(self):
        self.set_angle(90)

    def close_barrier(self):
        self.set_angle(0)

    def ready_barrier(self):
        self.set_angle(45)


print("=" * 50)
print("ESP32 Building A — slot reeds + exit ultrasonic + gate servos")
print("=" * 50)

slot_reeds = {n: ReedSwitch(p) for n, p in REED_PINS_SLOTS.items()}
exit_sensor = UltrasonicSensor(EXIT_US_TRIG, EXIT_US_ECHO)
entrance_servo = ServoDirect(SERVO_ENTRANCE)
exit_servo = ServoDirect(SERVO_EXIT)
entrance_servo.close_barrier()
exit_servo.close_barrier()
print("[Init] Sensors + servos ready")

prev_slot = {1: False, 2: False, 3: False, 4: False}
exit_cooldown_until = 0


def http_server():
    addr = usocket.getaddrinfo("0.0.0.0", 80)[0][-1]
    s = usocket.socket()
    s.setsockopt(usocket.SOL_SOCKET, usocket.SO_REUSEADDR, 1)
    s.bind(addr)
    s.listen(2)
    print("[HTTP] /ping on port 80")

    while True:
        try:
            cl, _ = s.accept()
            req = cl.recv(512).decode()
            if "/ping" in req:
                body = ujson.dumps({"status": "ok", "device": HTTP_DEVICE_LABEL})
                resp = (
                    "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                    "Content-Length: " + str(len(body)) + "\r\nConnection: close\r\n\r\n" + body
                )
            else:
                resp = "HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n"
            cl.send(resp.encode())
            cl.close()
        except Exception as e:
            print("[HTTP]", e)


_thread.start_new_thread(http_server, ())
time.sleep(2)


def send_slot_update(sensor_id, vehicle_detected):
    try:
        url = "{}/api/slot/update".format(SERVER_URL)
        data = ujson.dumps({"sensor_id": sensor_id, "vehicle_detected": vehicle_detected})
        resp = urequests.post(url, data=data, headers={"Content-Type": "application/json"})
        resp.close()
    except Exception as e:
        print("[Error] slot/update:", e)


def send_heartbeat():
    try:
        url = "{}/api/device/heartbeat".format(SERVER_URL)
        data = ujson.dumps({"device_id": DEVICE_ID})
        resp = urequests.post(url, data=data, headers={"Content-Type": "application/json"})
        resp.close()
    except Exception as e:
        print("[Error] heartbeat:", e)


def get_commands():
    url = "{}/api/hardware/commands/{}".format(SERVER_URL, DEVICE_ID)
    for _ in range(4):
        try:
            resp = urequests.get(url)
            try:
                result = resp.json()
            finally:
                resp.close()
            return result.get("establishments", {}), result.get("gate_commands", {})
        except Exception as e:
            print("[Warn] get_commands:", e)
            time.sleep(1)
    print("[Error] get_commands failed — check SERVER_URL, firewall, Flask on 0.0.0.0:5000")
    return {}, {}


def notify_exit():
    try:
        url = "{}/api/gate/exit".format(SERVER_URL)
        data = ujson.dumps({"establishment_id": ESTABLISHMENT_ID})
        resp = urequests.post(url, data=data, headers={"Content-Type": "application/json"})
        resp.close()
    except Exception as e:
        print("[Error] gate/exit:", e)


def read_slot_detected(reed):
    a = reed.is_active()
    time.sleep_ms(15)
    b = reed.is_active()
    return a == b and a


print("\n[Main] Server:", SERVER_URL, "device:", DEVICE_ID)
heartbeat_counter = 0

while True:
    try:
        for sn in (1, 2, 3, 4):
            detected = read_slot_detected(slot_reeds[sn])
            if detected != prev_slot[sn]:
                sid = SENSOR_ID_MAP[sn]
                print("[Slot {}] {}".format(sn, "ACTIVE" if detected else "clear"))
                send_slot_update(sid, detected)
                prev_slot[sn] = detected

        _, gate_commands = get_commands()
        pending = gate_commands.get(str(ESTABLISHMENT_ID), [])
        for cmd in pending:
            if cmd.get("gate") == "entrance":
                print("[Entrance] opening")
                entrance_servo.open_barrier()
                time.sleep(5)
                entrance_servo.close_barrier()
                print("[Entrance] closed")

        distance = exit_sensor.measure_distance()
        now_ms = time.ticks_ms()
        if (
            MIN_VALID_DISTANCE < distance < DETECTION_THRESHOLD
            and time.ticks_diff(now_ms, exit_cooldown_until) >= 0
        ):
            print("[Exit] vehicle {:.1f} cm — opening exit gate".format(distance))
            exit_servo.open_barrier()
            notify_exit()
            time.sleep(5)
            exit_servo.close_barrier()
            exit_cooldown_until = time.ticks_add(time.ticks_ms(), EXIT_COOLDOWN_MS)

        heartbeat_counter += 1
        if heartbeat_counter >= 5:
            send_heartbeat()
            heartbeat_counter = 0

        time.sleep(POLL_INTERVAL)
    except KeyboardInterrupt:
        break
    except Exception as e:
        print("[Error] main:", e)
        time.sleep(3)

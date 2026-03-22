"""
main.py - ESP32 Unit 2: Building C + Street Parking

Direct servo control using ESP32 GPIO PWM (NO PCA9685).
"""

import machine
import time
import urequests
import ujson
import _thread
import usocket

# ─── Configuration ──────────────────────────────────────────────────────
SERVER_URL = "http://192.168.1.13:5000"  # Flask server IP — update this
DEVICE_ID = 2                              # Device ID from the devices table
POLL_INTERVAL = 3
DETECTION_THRESHOLD = 10  # cm

EST_C_ID = 3          # Building C
EST_STREET_ID = 4    # Street Parking

# ─── Ultrasonic Sensor Pin Assignments ──────────────────────────────────
SENSORS = {
    "BLDG_C": {
        "slots": {
            1: {"trig": 2,  "echo": 36},
            2: {"trig": 5,  "echo": 39},
            3: {"trig": 16, "echo": 19},
            4: {"trig": 18, "echo": 12},
        },
        "exit": {"trig": 23, "echo": 34},
    },
    "STREET": {
        "slots": {
            1: {"trig": 13, "echo": 27},
            2: {"trig": 14, "echo": 25},
            3: {"trig": 15, "echo": 32},
            4: {"trig": 26, "echo": 35},
        },
    },
}

SENSOR_ID_MAP = {
    "BLDG_C": {1: "BLDG_C_SENS_1", 2: "BLDG_C_SENS_2", 3: "BLDG_C_SENS_3", 4: "BLDG_C_SENS_4"},
    "STREET": {1: "STREET_SENS_1", 2: "STREET_SENS_2", 3: "STREET_SENS_3", 4: "STREET_SENS_4"},
}

EST_ID_MAP = {"BLDG_C": EST_C_ID, "STREET": EST_STREET_ID}

# ─── Servo GPIO PWM Pin Assignments (NO external driver) ───────────────
# You must ensure these pins are NOT used by ultrasonic trig/echo above.
# Street Slot 1 uses GPIO 4 (strapping pin on ESP32 — if servo 1 never moves but others work,
# try changing STREET_SERVO_1 only after rewiring orange wire, e.g. to 16 only if you free that pin).
STREET_SERVO_1 = 4
SERVO_PINS = {
    "BLDG_C": {"entrance": 33, "exit": 0},
    "STREET": {"slots": {1: STREET_SERVO_1, 2: 17, 3: 21, 4: 22}},
}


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
print("ESP32 Unit 2: Building C + Street (Direct GPIO Servos)")
print("=" * 50)

# Sensors
slot_sensors = {}
exit_sensors = {}
for area in ["BLDG_C", "STREET"]:
    slot_sensors[area] = {}
    for slot_num, pins in SENSORS[area]["slots"].items():
        slot_sensors[area][slot_num] = UltrasonicSensor(pins["trig"], pins["echo"])
    if "exit" in SENSORS[area]:
        exit_sensors[area] = UltrasonicSensor(SENSORS[area]["exit"]["trig"], SENSORS[area]["exit"]["echo"])
    print("[Init] {} sensors OK".format(area))

# Servos
slot_servos = {"STREET": {}}
entrance_servos = {}
exit_gates_servos = {}

for slot_num, pin in SERVO_PINS["STREET"]["slots"].items():
    slot_servos["STREET"][slot_num] = ServoDirect(pin)
entrance_servos["BLDG_C"] = ServoDirect(SERVO_PINS["BLDG_C"]["entrance"])
exit_gates_servos["BLDG_C"] = ServoDirect(SERVO_PINS["BLDG_C"]["exit"])

for slot_num in [1, 2, 3, 4]:
    slot_servos["STREET"][slot_num].close_barrier()
entrance_servos["BLDG_C"].close_barrier()
exit_gates_servos["BLDG_C"].close_barrier()

print("[Init] All barriers closed")

exit_cooldown = 0
EXIT_COOLDOWN_MS = 30000
MIN_VALID_DISTANCE = 2  # cm — readings below this are sensor noise
_prev_street_slot1_action = None  # for one-line debug when Slot 1 command changes


def http_server():
    addr = usocket.getaddrinfo("0.0.0.0", 80)[0][-1]
    s = usocket.socket()
    s.setsockopt(usocket.SOL_SOCKET, usocket.SO_REUSEADDR, 1)
    s.bind(addr)
    s.listen(2)
    print("[HTTP] Health check server on port 80")

    while True:
        try:
            cl, cl_addr = s.accept()
            request_txt = cl.recv(512).decode()
            if "/ping" in request_txt:
                body = ujson.dumps({"status": "ok", "device": "ESP32_UNIT_2"})
                response = (
                    "HTTP/1.1 200 OK\r\n"
                    "Content-Type: application/json\r\n"
                    "Content-Length: " + str(len(body)) + "\r\n"
                    "Connection: close\r\n\r\n" + body
                )
            else:
                response = "HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n"
            cl.send(response.encode())
            cl.close()
        except Exception as e:
            print("[HTTP] Error:", e)


_thread.start_new_thread(http_server, ())

# Brief delay so Wi‑Fi / LWIP are stable before first HTTP (reduces ECONNABORTED right after boot)
time.sleep(2)


def send_slot_update(sensor_id, vehicle_detected):
    try:
        url = "{}/api/slot/update".format(SERVER_URL)
        data = ujson.dumps({"sensor_id": sensor_id, "vehicle_detected": vehicle_detected})
        resp = urequests.post(url, data=data, headers={"Content-Type": "application/json"})
        resp.close()
    except Exception as e:
        print("[Error] Slot update failed:", e)


def send_heartbeat():
    try:
        url = "{}/api/device/heartbeat".format(SERVER_URL)
        data = ujson.dumps({"device_id": DEVICE_ID})
        resp = urequests.post(url, data=data, headers={"Content-Type": "application/json"})
        resp.close()
    except Exception as e:
        print("[Error] Heartbeat failed:", e)


def get_commands():
    url = "{}/api/hardware/commands/{}".format(SERVER_URL, DEVICE_ID)
    last_err = None
    for attempt in range(1, 5):
        try:
            resp = urequests.get(url)
            try:
                result = resp.json()
            finally:
                resp.close()
            return result.get("establishments", {}), result.get("gate_commands", {})
        except Exception as e:
            last_err = e
            time.sleep(1)
    print("[Error] Get commands failed after retries:", last_err)
    print("[Hint] PC must run Flask on 0.0.0.0:5000; SERVER_URL must match PC IPv4; allow port 5000 in Windows Firewall.")
    return {}, {}


def notify_exit(est_id):
    try:
        url = "{}/api/gate/exit".format(SERVER_URL)
        data = ujson.dumps({"establishment_id": est_id})
        resp = urequests.post(url, data=data, headers={"Content-Type": "application/json"})
        resp.close()
    except Exception as e:
        print("[Error] Exit notification failed:", e)


print("\n[Main] Starting loop...")
print("[Main] Server:", SERVER_URL)
print("[Main] Device ID:", DEVICE_ID)
print("-" * 50)

heartbeat_counter = 0

while True:
    try:
        # 1) Read slot ultrasonic sensors and notify server on changes
        for area in ["BLDG_C", "STREET"]:
            for slot_num in [1, 2, 3, 4]:
                # Initialize previous states lazily
                if "prev_states" not in globals():
                    prev_states = {"BLDG_C": {1: False, 2: False, 3: False, 4: False}, "STREET": {1: False, 2: False, 3: False, 4: False}}

                distance = slot_sensors[area][slot_num].measure_distance()
                detected = MIN_VALID_DISTANCE < distance < DETECTION_THRESHOLD

                if detected != prev_states[area][slot_num]:
                    sensor_id = SENSOR_ID_MAP[area][slot_num]
                    print("[{} Slot{}] {}".format(area, slot_num, "DETECTED" if detected else "LEFT"))
                    send_slot_update(sensor_id, detected)
                    prev_states[area][slot_num] = detected

        # 2) Poll server for gate commands + street slot actions
        all_commands, gate_commands = get_commands()

        # Building C entrance gate (triggered by QR scan)
        bldg_c_gate = gate_commands.get(str(EST_C_ID), [])
        for cmd in bldg_c_gate:
            if cmd.get("gate") == "entrance":
                print("[BLDG_C Entrance] QR verified - opening entrance gate")
                entrance_servos["BLDG_C"].open_barrier()
                time.sleep(5)
                entrance_servos["BLDG_C"].close_barrier()
                print("[BLDG_C Entrance] Gate closed")

        # Street: slot servos only (no entrance/exit gates)
        street_commands = all_commands.get(str(EST_STREET_ID), [])
        for cmd in street_commands:
            try:
                slot_raw = cmd.get("slot_number", 0)
                slot_num = int(slot_raw)
            except (TypeError, ValueError):
                print("[STREET] Bad slot_number in command:", cmd)
                continue
            if slot_num < 1 or slot_num > 4:
                print("[STREET] slot_number out of range:", slot_num)
                continue
            action = str(cmd.get("servo_action", "close")).lower()
            if action == "open":
                slot_servos["STREET"][slot_num].open_barrier()
            elif action == "ready":
                slot_servos["STREET"][slot_num].ready_barrier()
            else:
                slot_servos["STREET"][slot_num].close_barrier()
            if slot_num == 1 and action != _prev_street_slot1_action:
                print("[STREET Slot1] servo -> {} (GPIO {})".format(action, STREET_SERVO_1))
                _prev_street_slot1_action = action

        # 3) Exit gate detection
        # Building C has exit gate sensor/servo; Street has no exit gate
        distance = exit_sensors["BLDG_C"].measure_distance()
        now_ms = time.ticks_ms()
        if MIN_VALID_DISTANCE < distance < DETECTION_THRESHOLD and time.ticks_diff(now_ms, exit_cooldown) > 0:
            print("[BLDG_C Exit] Vehicle detected ({:.1f}cm) - opening exit gate".format(distance))
            exit_gates_servos["BLDG_C"].open_barrier()
            notify_exit(EST_C_ID)
            time.sleep(5)
            exit_gates_servos["BLDG_C"].close_barrier()
            exit_cooldown = time.ticks_add(time.ticks_ms(), EXIT_COOLDOWN_MS)

        # 4) Heartbeat periodically
        heartbeat_counter += 1
        if heartbeat_counter >= 5:
            send_heartbeat()
            heartbeat_counter = 0

        time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        print("[Main] Shutting down...")
        break
    except Exception as e:
        print("[Error] Main loop:", e)
        time.sleep(5)
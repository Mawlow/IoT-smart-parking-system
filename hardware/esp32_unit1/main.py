"""
main.py - ESP32 Unit 1: Building A + Building B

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
DEVICE_ID = 1                              # Device ID from the devices table
POLL_INTERVAL = 3
DETECTION_THRESHOLD = 10  # cm

EST_A_ID = 1  # Building A
EST_B_ID = 2  # Building B

# ─── Ultrasonic Sensor Pin Assignments ──────────────────────────────────
SENSORS = {
    "BLDG_A": {
        "slots": {
            1: {"trig": 2,  "echo": 36},
            2: {"trig": 5,  "echo": 17},
            3: {"trig": 16, "echo": 19},
            4: {"trig": 18, "echo": 12},
        },
        "exit": {"trig": 23, "echo": 34},
    },
    "BLDG_B": {
        "slots": {
            1: {"trig": 13, "echo": 27},
            2: {"trig": 14, "echo": 25},
            3: {"trig": 15, "echo": 32},
            4: {"trig": 26, "echo": 35},
        },
        "exit": {"trig": 33, "echo": 39},
    },
}

SENSOR_ID_MAP = {
    "BLDG_A": {1: "BLDG_A_SENS_1", 2: "BLDG_A_SENS_2", 3: "BLDG_A_SENS_3", 4: "BLDG_A_SENS_4"},
    "BLDG_B": {1: "BLDG_B_SENS_1", 2: "BLDG_B_SENS_2", 3: "BLDG_B_SENS_3", 4: "BLDG_B_SENS_4"},
}

EST_ID_MAP = {"BLDG_A": EST_A_ID, "BLDG_B": EST_B_ID}

# ─── Servo GPIO PWM Pin Assignments (NO external driver) ───────────────
SERVO_PINS = {
    "BLDG_A": {"entrance": 21, "exit": 22},
    "BLDG_B": {"entrance": 4, "exit": 0},
}


# ─── Ultrasonic Sensor Class ─────────────────────────────────────────────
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


# ─── Direct Servo PWM Class ─────────────────────────────────────────────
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
        pulse_min = 500   # 0 degrees
        pulse_max = 2500  # 180 degrees
        pulse_us = pulse_min + (angle / 180) * (pulse_max - pulse_min)
        self._set_pulse_us(int(pulse_us))

    def open_barrier(self):
        self.set_angle(90)

    def close_barrier(self):
        self.set_angle(0)

    def ready_barrier(self):
        self.set_angle(45)


print("=" * 50)
print("ESP32 Unit 1: Building A + Building B (Direct GPIO Servos)")
print("=" * 50)

# Sensors
slot_sensors = {}
exit_sensors = {}
for bldg in ["BLDG_A", "BLDG_B"]:
    slot_sensors[bldg] = {}
    for slot_num, pins in SENSORS[bldg]["slots"].items():
        slot_sensors[bldg][slot_num] = UltrasonicSensor(pins["trig"], pins["echo"])
    exit_sensors[bldg] = UltrasonicSensor(SENSORS[bldg]["exit"]["trig"], SENSORS[bldg]["exit"]["echo"])
    print("[Init] {} sensors OK".format(bldg))

# Servos
entrance_servos = {}
exit_gates_servos = {}
for bldg in ["BLDG_A", "BLDG_B"]:
    entrance_servos[bldg] = ServoDirect(SERVO_PINS[bldg]["entrance"])
    exit_gates_servos[bldg] = ServoDirect(SERVO_PINS[bldg]["exit"])

for bldg in ["BLDG_A", "BLDG_B"]:
    entrance_servos[bldg].close_barrier()
    exit_gates_servos[bldg].close_barrier()

print("[Init] All barriers closed")

previous_states = {
    "BLDG_A": {1: False, 2: False, 3: False, 4: False},
    "BLDG_B": {1: False, 2: False, 3: False, 4: False},
}

exit_cooldown = {"BLDG_A": 0, "BLDG_B": 0}
EXIT_COOLDOWN_MS = 30000
MIN_VALID_DISTANCE = 2  # cm — readings below this are sensor noise


# ─── HTTP Health Check Server ───────────────────────────────────────────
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
                body = ujson.dumps({"status": "ok", "device": "ESP32_UNIT_1"})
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

# ─── Server Communication ───────────────────────────────────────────────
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


# ─── Main Loop ───────────────────────────────────────────────────────────
print("\n[Main] Starting loop...")
print("[Main] Server:", SERVER_URL)
print("[Main] Device ID:", DEVICE_ID)

heartbeat_counter = 0

while True:
    try:
        # 1) Read slot ultrasonic sensors
        for bldg in ["BLDG_A", "BLDG_B"]:
            for slot_num in [1, 2, 3, 4]:
                distance = slot_sensors[bldg][slot_num].measure_distance()
                detected = MIN_VALID_DISTANCE < distance < DETECTION_THRESHOLD

                if detected != previous_states[bldg][slot_num]:
                    sensor_id = SENSOR_ID_MAP[bldg][slot_num]
                    print("[{} Slot{}] {}".format(bldg, slot_num, "DETECTED" if detected else "LEFT"))
                    send_slot_update(sensor_id, detected)
                    previous_states[bldg][slot_num] = detected

        # 2) Poll server for gate commands
        all_commands, gate_commands = get_commands()

        for bldg, est_id in [("BLDG_A", EST_A_ID), ("BLDG_B", EST_B_ID)]:
            pending = gate_commands.get(str(est_id), [])
            for cmd in pending:
                if cmd.get("gate") == "entrance":
                    print("[{} Entrance] QR verified - opening entrance gate".format(bldg))
                    entrance_servos[bldg].open_barrier()
                    time.sleep(5)
                    entrance_servos[bldg].close_barrier()
                    print("[{} Entrance] Gate closed".format(bldg))

        # 3) Exit gate detection
        for bldg in ["BLDG_A", "BLDG_B"]:
            distance = exit_sensors[bldg].measure_distance()
            now_ms = time.ticks_ms()
            if MIN_VALID_DISTANCE < distance < DETECTION_THRESHOLD and time.ticks_diff(now_ms, exit_cooldown[bldg]) > 0:
                est_id = EST_ID_MAP[bldg]
                print("[{} Exit] Vehicle detected ({:.1f}cm) - opening exit gate".format(bldg, distance))
                exit_gates_servos[bldg].open_barrier()
                notify_exit(est_id)
                time.sleep(5)
                exit_gates_servos[bldg].close_barrier()
                exit_cooldown[bldg] = time.ticks_add(time.ticks_ms(), EXIT_COOLDOWN_MS)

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

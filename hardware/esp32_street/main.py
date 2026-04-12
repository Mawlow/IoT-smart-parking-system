"""
main.py — ESP32 Street parking only

Per-slot sensing: AB224 reed switches.
Per-slot barriers: SG90 servos (no building-style entrance/exit gates).
"""

import machine
import time
import urequests
import ujson
import _thread
import usocket

SERVER_URL = "http://192.168.1.1:5000"
DEVICE_ID = 4
ESTABLISHMENT_ID = 4
POLL_INTERVAL = 0.35
HTTP_DEVICE_LABEL = "ESP32_STREET"

REED_ACTIVE_LOW = True
REED_PINS_SLOTS = {1: 32, 2: 33, 3: 27, 4: 14}

# Slot barrier servos — use external 5 V supply; common GND with ESP32
SERVO_PINS_SLOTS = {1: 21, 2: 22, 3: 17, 4: 16}

SENSOR_ID_MAP = {
    1: "STREET_SENS_1",
    2: "STREET_SENS_2",
    3: "STREET_SENS_3",
    4: "STREET_SENS_4",
}


class ReedSwitch:
    def __init__(self, pin_num):
        self.pin = machine.Pin(pin_num, machine.Pin.IN, machine.Pin.PULL_UP)

    def is_active(self):
        v = self.pin.value()
        if REED_ACTIVE_LOW:
            return v == 0
        return v == 1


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
print("ESP32 Street — reeds + slot servos")
print("=" * 50)

slot_reeds = {n: ReedSwitch(p) for n, p in REED_PINS_SLOTS.items()}
slot_servos = {n: ServoDirect(SERVO_PINS_SLOTS[n]) for n in (1, 2, 3, 4)}
for n in (1, 2, 3, 4):
    slot_servos[n].close_barrier()
print("[Init] Reeds + servos ready")

prev_slot = {1: False, 2: False, 3: False, 4: False}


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

        all_commands, _ = get_commands()
        street_commands = all_commands.get(str(ESTABLISHMENT_ID), [])
        for cmd in street_commands:
            try:
                slot_num = int(cmd.get("slot_number", 0))
            except (TypeError, ValueError):
                continue
            if slot_num < 1 or slot_num > 4:
                continue
            action = str(cmd.get("servo_action", "close")).lower()
            if action == "open":
                slot_servos[slot_num].open_barrier()
            elif action == "ready":
                slot_servos[slot_num].ready_barrier()
            else:
                slot_servos[slot_num].close_barrier()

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

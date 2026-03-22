# Hardware Wiring Guide — 2 ESP32 Setup (Current Design)

This guide matches your latest requirement:

- **Building A, Building B, Building C:** no slot servos, only entrance + exit gate servos
- **Street Parking:** has 4 slot servos, no entrance gate, no exit gate

## Network (ESP32 cannot reach Flask)

If you see **`ECONNABORTED`** in the serial log, see **`hardware/ESP32_NETWORK.md`** (PC IP, firewall, router isolation).

## Electrical Notes

1. SG90 servos need external 5V power.
2. Connect ESP32 GND and external PSU GND together (common ground).
3. Use a voltage divider for HC-SR04 Echo because Echo is 5V.

## HC-SR04 Wiring (each sensor)

```
HC-SR04          ESP32
┌──────┐
│ VCC  │──────── 5V
│ Trig │──────── GPIO TRIG
│ Echo │──[1kΩ]── GPIO ECHO
│ GND  │──[2kΩ]── GND
└──────┘
```

## SG90 Servo Wiring (each servo)

```
SG90 Servo       ESP32 / PSU
┌──────────┐
│ Orange   │──── GPIO PWM (signal)
│ Red      │──── +5V external PSU
│ Brown    │──── GND (shared with ESP32)
└──────────┘
```

## ESP32 Unit 1 — Building A + Building B

### Sensor GPIOs

| Function        | Trig | Echo |
|---                |---:|---:|
| Building A Slot 1 | 2 | 36 (SP) |
| Building A Slot 2 | 5 | 17 |
| Building A Slot 3 | 16 | 19 |
| Building A Slot 4 | 18 | 12 |
| Building A Exit Sensor | 23 | 34 |
| Building B Slot 1 | 13 | 27 |
| Building B Slot 2 | 14 | 25 |
| Building B Slot 3 | 15 | 32 |
| Building B Slot 4 | 26 | 35 |
| Building B Exit Sensor | 33 | 39 (SN) |

### Servo GPIOs

| Function | GPIO |
|---|---:|
| Building A Entrance Gate | 21 |
| Building A Exit Gate | 22 |
| Building B Entrance Gate | 4 |
| Building B Exit Gate | 0 |

> **Note:** GPIO 36 is labeled **SP** and GPIO 39 is labeled **SN** on your board.
> GPIO 0 has an internal pull-up — servo may twitch briefly at boot but will not affect boot mode.

No slot servos for Building A and B.

## ESP32 Unit 2 — Building C + Street Parking

### Sensor GPIOs

| Function | Trig | Echo |
|---|---:|---:|
| Building C Slot 1 | 2 | 36 (SP) |
| Building C Slot 2 | 5 | 39 (SN) |
| Building C Slot 3 | 16 | 19 |
| Building C Slot 4 | 18 | 12 |
| Building C Exit Sensor | 23 | 34 |
| Street Slot 1 | 13 | 27 |
| Street Slot 2 | 14 | 25 |
| Street Slot 3 | 15 | 32 |
| Street Slot 4 | 26 | 35 |

Street has no exit sensor in current design.

### Servo GPIOs

| Function | GPIO |
|---|---:|
| Building C Entrance Gate | 33 |
| Building C Exit Gate | 0 |
| Street Slot 1 Barrier | 4 |
| Street Slot 2 Barrier | 17 |
| Street Slot 3 Barrier | 21 |
| Street Slot 4 Barrier | 22 |

> **Note:** GPIO 0 has an internal pull-up — servo may twitch briefly at boot but will not affect boot mode.

Street has no entrance/exit gate servos.

#### If Street Slot 1 servo does not move (others work)

1. **Serial log** — After uploading `esp32_unit2/main.py`, when the server sends `open`/`close` for Slot 1 you should see a line like `[STREET Slot1] servo -> open (GPIO 4)`. If you never see it, the app is not commanding Slot 1 (wrong establishment / reservation / API). If you see it but the horn does not move, it is **wiring, power, or servo**.
2. **GPIO 4** is an ESP32 **strapping** pin; a bad level at boot can be flaky. Prefer a short signal wire and common GND; power the SG90 from **5 V**, not the ESP32 3.3 V pin.
3. **Bench test** — Run `hardware/test_sensors_servos.py` on Unit 2 with `UNIT = 2`; the Street Slot 1 step exercises **GPIO 4** only for that servo.
4. **Change pin in firmware** — In `esp32_unit2/main.py`, set `STREET_SERVO_1 = <new_gpio>` and move the **orange (signal)** wire to that pin (must not clash with trig/echo in this guide). Update this table to match.

## Upload Files (Thonny)

### ESP32 Unit 1
- `hardware/esp32_unit1/boot.py` -> `/boot.py`
- `hardware/esp32_unit1/main.py` -> `/main.py`

### ESP32 Unit 2
- `hardware/esp32_unit2/boot.py` -> `/boot.py`
- `hardware/esp32_unit2/main.py` -> `/main.py`

### Bench test (optional)
- `hardware/test_sensors_servos.py` — open in Thonny, set `UNIT = 1` or `2` at the top, then **Run** (F5). It measures each HC-SR04 several times, then moves each servo **close → open → close** in order. Does not need Wi‑Fi or the Flask server.

### Arduino IDE (C++) — optional alternate firmware
- See `hardware/arduino/README.md`
- Sketches: `hardware/arduino/ESP32_Unit1_Parking/ESP32_Unit1_Parking.ino` and `ESP32_Unit2_Parking/ESP32_Unit2_Parking.ino` (same pins / logic as MicroPython; paste-friendly for class submission).


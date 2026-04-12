# Hardware Wiring Guide — 4 ESP32 (reeds + ultrasonic exit)

**Quick pin reference:** [`WIRING_SUMMARY.md`](WIRING_SUMMARY.md) (reeds, HC-SR04 exit, servos on one page).

Each **building** (A, B, C) has its **own ESP32**. **Street** parking has a **fourth** ESP32.

**Sensors:**
- **Slots (buildings + street):** **AB224** reed switches (one GPIO per slot).
- **Exit lane (buildings A, B, C only):** **HC-SR04** ultrasonic — unchanged from classic gate logic; **Echo must be divided to 3.3 V** (see below).

**Network issues** (`ECONNABORTED`, cannot reach Flask): see [`ESP32_NETWORK.md`](ESP32_NETWORK.md).

## Electrical notes

1. **SG90 servos** need a **5 V** supply with enough current; do **not** power all servos from the ESP32 3.3 V / weak 5 V pin.
2. **Common ground** between ESP32 GND, reed switch GND side, HC-SR04 GND, and servo PSU GND.
3. **Reed wiring (default in firmware):** internal **pull-up** on the GPIO; run the second reed lead to **GND**. When the magnet pulls the contacts **closed**, the GPIO reads **LOW** → firmware treats that as “active”. If your mounting is inverted, set `REED_ACTIVE_LOW = False` in that board’s `main.py`.

## AB224 reed switch (each slot — buildings and street)

```
ESP32 GPIO ────────┬──── one reed contact
                   │
                  [ Reed AB224 ]
                   │
GND ───────────────┴──── other reed contact
```

Use **one GPIO per reed** (no divider). Keep leads short to reduce noise.

## HC-SR04 — exit lane only (buildings A, B, C)

**Trig** can connect straight to the ESP32 GPIO (3.3 V logic is enough to trigger the module). **Echo is 5 V** on most modules — use a **voltage divider** so the ESP32 echo pin never sees 5 V.

```
HC-SR04          ESP32
┌──────┐
│ VCC  │──────── 5V
│ Trig │──────── GPIO 23 (EXIT_US_TRIG)
│ Echo │──[1kΩ]── GPIO 34 (EXIT_US_ECHO)
│      │──[2kΩ]── GND
│ GND  │──────── GND
└──────┘
```

GPIO **34** is input-only (fine for Echo). Pins **`EXIT_US_TRIG` / `EXIT_US_ECHO`** are set in each `esp32_building_*/main.py` if you need to move wires.

## SG90 servo (each)

```
SG90           ESP32 / 5 V PSU
Orange (SIG) ─── GPIO PWM
Red (VCC)    ─── +5 V external PSU
Brown (GND)  ─── GND (shared with ESP32)
```

---

## Shared pin plan (Buildings A, B, C)

The **same GPIO numbers** are used on each of the three building boards so you can duplicate the wiring; only the **firmware folder** and **`DEVICE_ID`** change.

### Reed switches — slots only (pull-up)

| Function | GPIO |
|----------|-----:|
| Slot 1   | 32   |
| Slot 2   | 33   |
| Slot 3   | 27   |
| Slot 4   | 14   |

### HC-SR04 — exit lane

| Function | GPIO |
|----------|-----:|
| Trig     | 23   |
| Echo     | 34   (via 1kΩ / 2kΩ divider to GND) |

### Gate servos (PWM)

| Function   | GPIO |
|-----------|-----:|
| Entrance  | 21   |
| Exit      | 22   |

**Firmware paths (Thonny):**

| Board      | Copy to device      |
|-----------|---------------------|
| Building A | `hardware/esp32_building_a/boot.py` → `/boot.py` |
|            | `hardware/esp32_building_a/main.py` → `/main.py` |
| Building B | `hardware/esp32_building_b/boot.py` → `/boot.py` |
|            | `hardware/esp32_building_b/main.py` → `/main.py` |
| Building C | `hardware/esp32_building_c/boot.py` → `/boot.py` |
|            | `hardware/esp32_building_c/main.py` → `/main.py` |

Set **`WIFI_SSID` / `WIFI_PASSWORD`** in each `boot.py`. Set **`SERVER_URL`** in each `main.py` to `http://<PC_LAN_IP>:5000`.

| Building | `DEVICE_ID` in `main.py` | DB `devices.id` |
|----------|-------------------------:|----------------:|
| A        | 1                        | 1               |
| B        | 2                        | 2               |
| C        | 3                        | 3               |

---

## Street parking ESP32 (fourth board)

### Reed switches (slots only)

| Slot | GPIO |
|-----|-----:|
| 1    | 32   |
| 2    | 33   |
| 3    | 27   |
| 4    | 14   |

No exit ultrasonic in firmware (open lot — slot reeds only).

### Slot barrier servos

| Slot | GPIO |
|-----|-----:|
| 1    | 21   |
| 2    | 22   |
| 3    | 17   |
| 4    | 16   |

**Thonny:** `hardware/esp32_street/boot.py` and `hardware/esp32_street/main.py` → `/boot.py`, `/main.py`.

- **`DEVICE_ID` = 4** (must match `devices` table).
- **`ESTABLISHMENT_ID` = 4** (Side Street Parking).

---

## Bench test

- **`hardware/test_one_reed.py`** — simplest check: **one GPIO**, one reed, and a magnet. Set `GPIO_PIN` at the top, Run in Thonny; watch the serial console when you move the magnet.
- **`hardware/test_sensors_servos.py`** — set **`BOARD`** to `'A'`…`'C'` for **slot reeds + exit HC-SR04 + gate servos**; `'STREET'` for **reeds + four slot servos** only.

---

## Arduino IDE (optional)

The sketches under `hardware/arduino/` still target the **older 2-board + ultrasonic** layout. For class submission or Arduino builds, port pin constants from the MicroPython `main.py` files above or use MicroPython as the reference firmware.

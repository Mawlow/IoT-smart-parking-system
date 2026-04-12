# Arduino IDE — ESP32 parking hardware (C++)

These sketches implement the **older two-board design** with **HC-SR04** ultrasonic sensors (`ESP32_Unit1_Parking`, `ESP32_Unit2_Parking`).

The **current** product wiring is:

- **4× ESP32** (one per establishment)
- **AB224 reed switches** on slots (see `../WIRING_GUIDE.md`)
- **MicroPython** firmware in `../esp32_building_a/`, `esp32_building_b/`, `esp32_building_c/`, and `../esp32_street/`

Use **MicroPython** as the authoritative firmware unless you port this Arduino code to four sketches and reed GPIO reads yourself.

## Requirements (Arduino path only)

1. **Arduino IDE** 2.x with **ESP32** board support (`https://espressif.github.io/arduino-esp32/package_esp32_index.json`).
2. **Libraries:** **ArduinoJson** (v6.x), **ESP32Servo** (or similar).

## Sketches (legacy 2-unit layout)

| Folder | Original intent |
|--------|-----------------|
| `ESP32_Unit1_Parking/` | Building A + B on one board |
| `ESP32_Unit2_Parking/` | Building C + Street on one board |

Pins matched the previous `esp32_unit1/main.py` / `esp32_unit2/main.py` (removed in favor of the four MicroPython trees above).

## Before upload (Arduino)

Set `WIFI_SSID`, `WIFI_PASSWORD`, `SERVER_URL`, and `DEVICE_ID` in the `.ino` file. `DEVICE_ID` must match the `devices` table (today’s DB expects **1–4** with one row per establishment — Arduino sketches would need a matching split into four programs to align).

## Ping endpoint

Each sketch exposes HTTP **`/ping`** on port **80** for a quick reachability check, same idea as the MicroPython health server.

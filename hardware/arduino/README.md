# Arduino IDE — ESP32 parking hardware (C++)

These sketches mirror the MicroPython firmware in `esp32_unit1/main.py` and `esp32_unit2/main.py`.  
**They do not replace** the MicroPython files; they are an alternate way to program the boards.

## Requirements

1. **Arduino IDE** 2.x (or 1.8.x) with **ESP32 board support**  
   - Board manager URL: `https://espressif.github.io/arduino-esp32/package_esp32_index.json`  
   - Install board package **esp32** (Espressif).

2. **Libraries** (Library Manager → search → Install):
   - **ArduinoJson** by Benoit Blanchon (v6.x)
   - **ESP32Servo** by Kevin Harrington / Madhav Kanbur (or similar ESP32 Servo library)

3. **Board settings** (example): Board = your ESP32 module, Upload speed as needed, **Partition Scheme** with enough app space if uploads fail.

## Sketches

| Folder | Upload to |
|--------|-----------|
| `ESP32_Unit1_Parking/` | ESP32 that manages Building A + B |
| `ESP32_Unit2_Parking/` | ESP32 that manages Building C + Street |

## Before upload

Open the `.ino` file and set:

- `WIFI_SSID` / `WIFI_PASSWORD`
- `SERVER_URL` — same PC IP and port as Flask (e.g. `http://192.168.1.13:5000`)
- `DEVICE_ID` — `1` for Unit 1, `2` for Unit 2 (must match `devices` table)

Pins match `hardware/WIRING_GUIDE.md` and the MicroPython `main.py` files.

## Ping / admin “online” check

Each sketch starts a small TCP server on **port 80** responding to HTTP paths containing `/ping` with JSON, like the MicroPython health server.

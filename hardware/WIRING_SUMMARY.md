# Wiring summary — Reeds, ultrasonic, servos

Quick reference: **one ESP32 per building** (A, B, C) plus **one for Street**. Pin numbers are **the same on every building board**; only the **firmware** and **`DEVICE_ID`** change. Full detail: [`WIRING_GUIDE.md`](WIRING_GUIDE.md).

---

## Power & ground (all boards)

| Rule | Detail |
|------|--------|
| **SG90** | Power from **external 5 V** with adequate current; not from the ESP32 3.3 V pin. |
| **Common GND** | Tie ESP32 GND, servo PSU GND, HC-SR04 GND, and reed “low” side to the same ground. |

---

## AB224 reed switch (every slot, every building + street)

Firmware uses **internal pull-up**. **Closed contact = LOW** = “active”, unless you set `REED_ACTIVE_LOW = False` in that board’s `main.py`.

| From | To |
|------|-----|
| Reed terminal **A** | **GPIO** (see building tables below) |
| Reed terminal **B** | **GND** |

---

## HC-SR04 ultrasonic (exit lane — **each building ESP32 only**)

**Not** installed on the Street ESP32. **Echo is 5 V** on typical modules → use a **divider** to GPIO 34.

| HC-SR04 pin | Connection |
|-------------|------------|
| **VCC** | 5 V |
| **GND** | GND |
| **Trig** | GPIO **23** |
| **Echo** | **1 kΩ** to GPIO **34**, from that node **2 kΩ** to **GND** |

---

## SG90 servo (signal / power)

| Servo wire | Connection |
|------------|--------------|
| **Orange** (signal) | ESP32 **GPIO** (PWM) |
| **Red** (VCC) | **+5 V** external supply |
| **Brown** (GND) | **GND** (shared with ESP32) |

---

## Building A — its own ESP32

| Firmware (Thonny) | `hardware/esp32_building_a/` → `/boot.py`, `/main.py` |
|-------------------|--------------------------------------------------------|
| **`DEVICE_ID`** | **1** (must match `devices` table) |

| Part | Role | GPIO |
|------|------|-----:|
| Reed | Slot 1 | 32 |
| Reed | Slot 2 | 33 |
| Reed | Slot 3 | 27 |
| Reed | Slot 4 | 14 |
| HC-SR04 | Exit Trig | 23 |
| HC-SR04 | Exit Echo (divider) | 34 |
| Servo | Entrance gate | 21 |
| Servo | Exit gate | 22 |

```
   Slot reeds (32,33,27,14) + GND     HC-SR04 exit: Trig 23, Echo→[1k]→34, [2k]→GND
              │                              │
              ▼                              ▼
        ┌─────────────────────────────────────────┐
        │  ESP32 — Building A only                │
        │  Servos: Entrance 21, Exit 22         │
        └──────────────────┬────────────────────┘
                           GND + 5V servos / sensor common
```

---

## Building B — its own ESP32

| Firmware (Thonny) | `hardware/esp32_building_b/` → `/boot.py`, `/main.py` |
|-------------------|--------------------------------------------------------|
| **`DEVICE_ID`** | **2** |

| Part | Role | GPIO |
|------|------|-----:|
| Reed | Slot 1 | 32 |
| Reed | Slot 2 | 33 |
| Reed | Slot 3 | 27 |
| Reed | Slot 4 | 14 |
| HC-SR04 | Exit Trig | 23 |
| HC-SR04 | Exit Echo (divider) | 34 |
| Servo | Entrance gate | 21 |
| Servo | Exit gate | 22 |

Hardware layout matches **Building A**; this board only serves **Building B** parking in software.

---

## Building C — its own ESP32

| Firmware (Thonny) | `hardware/esp32_building_c/` → `/boot.py`, `/main.py` |
|-------------------|--------------------------------------------------------|
| **`DEVICE_ID`** | **3** |

| Part | Role | GPIO |
|------|------|-----:|
| Reed | Slot 1 | 32 |
| Reed | Slot 2 | 33 |
| Reed | Slot 3 | 27 |
| Reed | Slot 4 | 14 |
| HC-SR04 | Exit Trig | 23 |
| HC-SR04 | Exit Echo (divider) | 34 |
| Servo | Entrance gate | 21 |
| Servo | Exit gate | 22 |

Hardware layout matches **Building A**; this board only serves **Building C** parking in software.

---

## Street parking — fourth ESP32 (no building-style exit ultrasonic)

| Firmware (Thonny) | `hardware/esp32_street/` → `/boot.py`, `/main.py` |
|-------------------|-----------------------------------------------------|
| **`DEVICE_ID`** | **4** |

| Part | Role | GPIO |
|------|------|-----:|
| Reed | Slot 1 | 32 |
| Reed | Slot 2 | 33 |
| Reed | Slot 3 | 27 |
| Reed | Slot 4 | 14 |
| Servo | Slot 1 barrier | 21 |
| Servo | Slot 2 barrier | 22 |
| Servo | Slot 3 barrier | 17 |
| Servo | Slot 4 barrier | 16 |

**No** HC-SR04 on this board in current firmware (open lot; slot barriers only).

# IoT-Based Smart Parking System

A complete IoT-based smart parking system prototype with web application, QR-based access control, e-wallet system, and ESP32 hardware integration.

## System Architecture

```
┌──────────────────┐   HTTP / WebSocket    ┌────────────────────────────┐
│  Web browser     │ ◄──────────────────► │  Flask + Flask-SocketIO    │
│  (admin / driver)│                      │  Port 5000 (bind 0.0.0.0)  │
└──────────────────┘                      └─────────────┬──────────────┘
                                                          │
                                              ┌───────────┴───────────┐
                                              │  MySQL (e.g. XAMPP)   │
                                              │  users, slots, wallet │
                                              │  reservations, logs   │
                                              └───────────────────────┘

        HTTP REST over Wi‑Fi (ESP32 ↔ PC running Flask)
    ┌─────────────────────────────┬─────────────────────────────┐
    ▼                             ▼                             │
┌─────────────────┐       ┌─────────────────┐                   │
│  ESP32 Unit 1   │       │  ESP32 Unit 2   │                   │
│  Building A + B │       │  Building C +   │                   │
│  HC-SR04 slots  │       │  Street Parking │                   │
│  + exit sensors │       │  HC-SR04 slots  │                   │
│  Gate servos    │       │  Bldg C gates;  │                   │
│  (no slot srv)  │       │  Street barriers│                   │
└─────────────────┘       └─────────────────┘                   │
                                                                  │
┌──────────────────┐  Serial / keyboard wedge                    │
│  USB QR scanner  │ ──► qr_scanner_bridge.py ──► /api/qr/verify  │
└──────────────────┘
```

**Hardware layout (current design):** Buildings A, B, and C use **entrance + exit gate servos** only (no per-slot servos). **Street** uses **four slot barrier servos** and has no entrance/exit gates. Full pin tables and power notes are in [`hardware/WIRING_GUIDE.md`](hardware/WIRING_GUIDE.md).

## Features

### Admin Panel
- Real-time dashboard monitoring all 4 establishments (16 slots)
- View slot status: Available / Reserved / Occupied
- Manage reservations (complete, cancel with refund)
- User management (activate/deactivate accounts)
- System logs and gate event history
- Live WebSocket updates

### Driver Portal
- Account registration with plate number
- Browse all parking areas and slot availability
- Reserve parking slots with one click
- E-wallet system (top-up, deductions, refunds)
- QR code generation for gate access
- Reservation history and management

### Hardware (IoT)
- **2× ESP32** controllers (MicroPython): Unit 1 = Buildings A & B; Unit 2 = Building C & Street
- Ultrasonic sensors (HC-SR04) for occupancy and exit detection
- SG90 servos for building gates and street slot barriers
- Polls Flask for gate/slot commands; reports sensor readings over Wi‑Fi

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Web Framework | Python Flask |
| Database | MySQL (XAMPP) |
| Real-time | Flask-SocketIO |
| Hardware | ESP32 + MicroPython |
| QR Codes | qrcode library + USB scanner |
| Frontend | Bootstrap 5, Bootstrap Icons |

## Project Structure

```
IoT parking system/
├── app.py                      # Flask application entry point
├── config.py                   # MySQL and app settings (env vars supported)
├── models.py                   # Database models
├── setup_db.py                 # One-time DB creation + seed data
├── requirements.txt            # Python dependencies
│
├── routes/
│   ├── auth.py
│   ├── admin.py
│   ├── driver.py
│   └── api.py                  # REST API for ESP32 & QR bridge
│
├── templates/                  # Jinja2 HTML (admin, driver, auth)
├── static/qrcodes/             # Generated QR images
├── database/schema.sql         # Reference schema (setup_db.py is authoritative for fresh install)
│
└── hardware/
    ├── esp32_unit1/            # Building A + B — boot.py, main.py
    ├── esp32_unit2/            # Building C + Street — boot.py, main.py
    ├── WIRING_GUIDE.md         # Pinout, power, Thonny upload paths
    ├── ESP32_NETWORK.md        # Fix ECONNABORTED / firewall / AP isolation
    ├── test_sensors_servos.py  # Optional bench test (set UNIT = 1 or 2)
    ├── qr_scanner_bridge.py    # USB scanner → HTTP verify
    └── arduino/                # Optional C++ sketches (see arduino/README.md)
```

---

## How to set up the system

Follow these steps in order: **PC software and database first**, then **network**, then **ESP32 firmware**, then **QR bridge** if you use physical scanners.

### Prerequisites

- **Python 3.8+**
- **MySQL** (e.g. **XAMPP** with MySQL started)
- **Two ESP32** boards flashed with **MicroPython**
- **Thonny** (or another tool) to copy `boot.py` / `main.py` to each board
- Optional: **USB QR scanner** (keyboard wedge) for entrance/exit lanes

### Step 1 — Python environment and dependencies

From the repository root (the folder that contains `app.py` and `requirements.txt`):

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Step 2 — MySQL credentials

- **`config.py`** reads `MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`, and `MYSQL_DB` from the environment, with defaults: `localhost`, `root`, empty password, database `smart_parking`.
- **`setup_db.py`** uses its own constants at the top (`MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`). **Set these to match** whatever you use for XAMPP (often `root` with no password). After the first setup, prefer aligning Flask with the same values via environment variables or `config.py`.

Start **MySQL** in XAMPP before the next step.

### Step 3 — Create the database and seed data

```bash
python setup_db.py
```

This creates the `smart_parking` database, tables, and seed data including:

- **Admin:** `admin` / `admin123`
- **Demo driver:** `driver1` / `driver123`
- Four establishments, 16 slots, and **two device rows** (IDs **1** and **2**) for the two ESP32 units

### Step 4 — Run the web server

```bash
python app.py
```

The app listens on **`0.0.0.0:5000`**, so other devices on the LAN can reach it.

- On the PC: [http://127.0.0.1:5000](http://127.0.0.1:5000) or [http://localhost:5000](http://localhost:5000)
- From a phone or ESP32: `http://<YOUR_PC_LAN_IP>:5000` (find IPv4 with `ipconfig` on Windows)

### Step 5 — LAN checklist for ESP32

If boards cannot reach the server (`ECONNABORTED`, timeouts), see **[`hardware/ESP32_NETWORK.md`](hardware/ESP32_NETWORK.md)**. In short:

1. Set **`SERVER_URL`** in both `hardware/esp32_unit1/main.py` and `hardware/esp32_unit2/main.py` to `http://<YOUR_PC_LAN_IP>:5000`.
2. Allow **inbound TCP 5000** on Windows Firewall (or allow Python) for **Private** networks.
3. Disable **AP / client isolation** on the router if Wi‑Fi clients cannot talk to each other.

### Step 6 — Wire and power the hardware

1. Read **[`hardware/WIRING_GUIDE.md`](hardware/WIRING_GUIDE.md)** for HC-SR04 dividers, **external 5 V for servos**, and **common ground** between ESP32 and the servo supply.
2. Build **Unit 1** (Buildings A + B) and **Unit 2** (Building C + Street) per the guide’s GPIO tables.

Optional: run **`hardware/test_sensors_servos.py`** in Thonny with `UNIT = 1` or `2` to exercise sensors and servos without Wi‑Fi or Flask.

### Step 7 — Flash each ESP32 (Thonny)

**ESP32 Unit 1 (Building A + B)**

| Copy from | To device |
|-----------|-----------|
| `hardware/esp32_unit1/boot.py` | `/boot.py` |
| `hardware/esp32_unit1/main.py` | `/main.py` |

**ESP32 Unit 2 (Building C + Street)**

| Copy from | To device |
|-----------|-----------|
| `hardware/esp32_unit2/boot.py` | `/boot.py` |
| `hardware/esp32_unit2/main.py` | `/main.py` |

In **each** `boot.py`, set `WIFI_SSID` and `WIFI_PASSWORD` for your network.

In **`esp32_unit1/main.py`:**

- `SERVER_URL` — your Flask PC URL (Step 5).
- `DEVICE_ID = 1` — must match the first seeded device in the `devices` table.

In **`esp32_unit2/main.py`:**

- Same `SERVER_URL`.
- `DEVICE_ID = 2` — second device row.

Reset both boards after saving. Check the serial console for Wi‑Fi connect messages and HTTP polling.

**Alternative firmware:** C++ sketches and notes are under [`hardware/arduino/README.md`](hardware/arduino/README.md).

### Step 8 — QR scanner bridge (optional)

For a **USB scanner** that types digits like a keyboard:

1. Install bridge dependencies if needed: `pip install requests keyboard` (the `keyboard` module may require **running the script as Administrator** on Windows).
2. Edit `hardware/qr_scanner_bridge.py`: set `SERVER_URL` if the server is not on the same machine (`http://localhost:5000` is fine on the PC that runs Flask).
3. Set **`ESTABLISHMENT_ID`** and **`GATE_MODE`** (`entrance` / `exit`) for **that physical gate**. With `AUTO_FETCH_CONFIG = True`, defaults can be pulled from admin **Settings** (`scanner_establishment_id`, `scanner_gate_mode`).
4. Run:

```bash
python hardware/qr_scanner_bridge.py
```

Use one bridge process (or one configured scanner PC) per lane as needed.

---

## API Endpoints (summary)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/slot/update` | Update slot sensor reading (from ESP32) |
| GET | `/api/slots` | Get all slot statuses |
| GET | `/api/slots/<est_id>` | Get slots for specific establishment |
| POST | `/api/qr/verify` | Verify QR code at entrance gate |
| POST | `/api/gate/exit` | Notify exit gate opened (from ESP32) |
| GET | `/api/reservation/<id>` | Get reservation details |
| GET | `/api/establishments` | Get all establishments with counts |
| GET | `/api/hardware/commands/<device_id>` | ESP32 polls for servo commands |

See `routes/api.py` for the full set of routes and payloads.

## Hardware reference

Pin assignments and electrical notes are maintained in **[`hardware/WIRING_GUIDE.md`](hardware/WIRING_GUIDE.md)** (not duplicated here, to avoid drift).

## Default Accounts

| Role | Username | Password |
|------|----------|----------|
| Admin | admin | admin123 |
| Driver | driver1 | driver123 |

## Workflow

1. **Driver registers** and tops up e-wallet.
2. **Driver browses** available parking areas.
3. **Driver reserves** a slot (fee deducted per app rules).
4. **QR code generated** with a unique reservation code.
5. **At a building entrance**, driver scans QR → entrance gate opens (where configured).
6. **Reserved slot** is tracked in software; **building** areas use gate servos only, **street** uses **slot barrier** servos when the server commands them.
7. **Ultrasonic sensors** report distance → slot can show **occupied** when a vehicle is detected.
8. **Exit sensor / flow** can trigger **exit gate** behavior for buildings that have exit hardware.
9. **Reservation** completes when the session ends (per app logic).

## License

This project is a prototype for educational/demonstration purposes.

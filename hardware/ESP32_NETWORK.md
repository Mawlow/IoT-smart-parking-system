# ESP32 ↔ PC connection (`ECONNABORTED` / cannot reach server)

If the serial log shows **`[Errno 113] ECONNABORTED`** or **`Get commands failed`**, Wi‑Fi is usually OK but the ESP32 cannot open TCP to your Flask PC.

## 1. Correct PC IP in `main.py`

On the PC, run **`ipconfig`** and find **IPv4** on the same Wi‑Fi adapter (e.g. `192.168.1.xx`).

Set **`SERVER_URL`** in each board’s `main.py` (`esp32_building_a`, `esp32_building_b`, `esp32_building_c`, `esp32_street`) to:

`http://THAT_IP:5000`

(Re-upload `main.py` to each ESP32 after changing it.)

## 2. Flask must listen on all interfaces

Start the app so it binds **`0.0.0.0`**, not only `127.0.0.1`:

- This project’s `app.py` uses `host="0.0.0.0", port=5000` when you run `python app.py`.

If you use another launcher, ensure it does the same.

## 3. Windows Firewall (very common)

Allow **inbound TCP port 5000** for **Private** networks, or allow **Python** when Windows asks.

Quick test from another device on the same Wi‑Fi: in a browser open  
`http://YOUR_PC_IP:5000/`  
If it never loads, the firewall or IP is wrong.

## 4. Router “AP isolation” / client isolation

Some routers (including some **ZTE** models) block **Wi‑Fi clients from talking to each other**.  
Turn **off** “AP isolation”, “WLAN isolation”, or “guest network isolation” for the SSID the ESP32 uses.

## 5. After boot, retries

Firmware retries HTTP a few times and waits briefly after Wi‑Fi; if it still fails, fix IP / firewall / router first.

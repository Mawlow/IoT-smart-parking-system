"""
qr_scanner_bridge.py
Runs on the PC connected to a USB QR scanner (keyboard wedge).

Sends scanned codes to Flask ``/api/qr/verify``. Works with the current layout:
four establishments, four ESP32s (MicroPython in ``hardware/esp32_building_*`` /
``esp32_street``); gate / slot behavior is driven from the server after verify.

The scanner emulates a keyboard — this script captures input and POSTs JSON.

Usage:
    python qr_scanner_bridge.py

Requirements:
    pip install requests keyboard
"""

import requests
import time
import sys

SERVER_URL = "http://localhost:5000"
ESTABLISHMENT_ID = 1  # Change per scanner location (must match gate’s establishment)
# Use "entrance" at the entry lane — otherwise the server never queues the entrance servo.
GATE_MODE = "entrance"  # "entrance" | "exit"
AUTO_FETCH_CONFIG = True  # Pull defaults from admin dashboard settings

print("=" * 50)
print("  Smart Parking - QR Scanner Bridge")
print(f"  Server: {SERVER_URL}")
print(f"  Establishment ID: {ESTABLISHMENT_ID}")
print(f"  Gate mode: {GATE_MODE}")
print("=" * 50)
print("\nWaiting for QR code scans...")
print("(Scanner input will be captured automatically)\n")


def load_remote_config(silent=False):
    """Fetch scanner establishment and gate mode from server settings."""
    global ESTABLISHMENT_ID, GATE_MODE
    if not AUTO_FETCH_CONFIG:
        return
    try:
        response = requests.get(f"{SERVER_URL}/api/scanner/config", timeout=5)
        response.raise_for_status()
        cfg = response.json()
        new_est = int(cfg.get("establishment_id", ESTABLISHMENT_ID))
        new_mode = str(cfg.get("gate_mode", GATE_MODE)).strip().lower()
        if new_mode not in ("entrance", "exit"):
            new_mode = GATE_MODE

        changed = new_est != ESTABLISHMENT_ID or new_mode != GATE_MODE
        ESTABLISHMENT_ID = new_est
        GATE_MODE = new_mode

        if not silent or changed:
            print("  [CONFIG] Loaded from server:")
            print(f"           Establishment ID: {ESTABLISHMENT_ID}")
            print(f"           Gate mode: {GATE_MODE}")
            if str(GATE_MODE).lower() == "exit":
                print("  [WARN] Gate mode is EXIT — entrance QR will NOT open the entry servo.")
                print("         Set admin Settings → Gate Mode to Entrance, or set GATE_MODE = 'entrance' here.")
            print()
    except Exception as e:
        if not silent:
            print(f"  [CONFIG] Using local defaults ({e})")
            print()


def verify_qr_code(code):
    """Send scanned QR code to server for verification."""
    try:
        response = requests.post(
            f"{SERVER_URL}/api/qr/verify",
            json={
                "code": code.strip(),
                "establishment_id": ESTABLISHMENT_ID,
                "gate": GATE_MODE,
            },
            timeout=5,
        )
        # Parse JSON safely (server might return HTML error page or empty body)
        try:
            result = response.json()
        except ValueError:
            content_type = response.headers.get("Content-Type", "")
            print(f"  [ERROR] Server response is not valid JSON (status {response.status_code})")
            if "application/json" not in content_type:
                print(f"  Content-Type: {content_type}")
            if response.text:
                print(f"  Body: {response.text[:300]}")
            else:
                print("  Body: (empty)")
            return False

        if result.get("valid"):
            reservation = result.get("reservation", {})
            print(f"  [OK] ACCESS GRANTED")
            print(f"       Driver: {reservation.get('username')}")
            print(f"       Plate: {reservation.get('plate_number', 'N/A')}")
            print(f"       Slot: P{reservation.get('slot_number')}")
            print(f"       Action: {result.get('action')}")
            billing = result.get("billing")
            if billing:
                print(f"       Hours: {billing.get('parked_hours')}")
                print(f"       Total fee: ₱{billing.get('total_fee', 0):.2f}")
                print(f"       Extra charged on exit: ₱{billing.get('additional_fee', 0):.2f}")
                if billing.get("payment_mode") == "cash":
                    print("       Payment mode: CASH (walk-in)")
                else:
                    print(f"       Wallet after deduction: ₱{billing.get('wallet_balance', 0):.2f}")
            return True
        else:
            print(f"  [DENIED] {result.get('message', 'Access denied')}")
            billing = result.get("billing")
            if billing:
                print(f"       Required now: ₱{billing.get('additional_fee', 0):.2f}")
                print(f"       Current wallet: ₱{billing.get('wallet_balance', 0):.2f}")
            return False

    except requests.exceptions.ConnectionError:
        print("  [ERROR] Cannot connect to server. Is Flask running on", SERVER_URL, "?")
        return False
    except requests.exceptions.Timeout:
        print("  [ERROR] Server did not respond in time")
        return False
    except Exception as e:
        print(f"  [ERROR] {e}")
        return False


def main():
    """
    Main loop that reads QR scanner input.
    USB QR scanners typically send characters followed by Enter (newline).
    """
    buffer = ""
    load_remote_config()

    print("Mode: Standard Input (USB Scanner as keyboard)")
    print("You can also type/paste a reservation code manually.\n")

    while True:
        try:
            load_remote_config(silent=True)
            code = input("Scan QR / Enter code > ").strip()
            if code:
                print(f"\n  Scanned: {code} [{GATE_MODE.upper()}]")
                verify_qr_code(code)
                print()
        except KeyboardInterrupt:
            print("\n\nScanner bridge stopped.")
            sys.exit(0)
        except EOFError:
            time.sleep(0.1)


if __name__ == "__main__":
    main()

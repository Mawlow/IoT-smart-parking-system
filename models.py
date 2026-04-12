import uuid
import os
import math
import qrcode
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime


class User(UserMixin):
    def __init__(self, user_data):
        self.id = user_data["id"]
        self.username = user_data["username"]
        self.email = user_data["email"]
        self.password_hash = user_data["password_hash"]
        self.role = user_data["role"]
        self.wallet_balance = float(user_data.get("wallet_balance", 0))
        self.plate_number = user_data.get("plate_number")
        self.phone = user_data.get("phone")
        self.created_at = user_data.get("created_at")
        self.is_active_user = user_data.get("is_active", True)

    @staticmethod
    def get_by_id(user_id):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        user_data = cur.fetchone()
        cur.close()
        if user_data:
            return User(user_data)
        return None

    @staticmethod
    def get_by_username(username):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE username = %s", (username,))
        user_data = cur.fetchone()
        cur.close()
        if user_data:
            return User(user_data)
        return None

    @staticmethod
    def get_by_email(email):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE email = %s", (email,))
        user_data = cur.fetchone()
        cur.close()
        if user_data:
            return User(user_data)
        return None

    @staticmethod
    def create(username, email, password, role="driver", plate_number=None, phone=None):
        from app import mysql

        password_hash = generate_password_hash(password)
        cur = mysql.connection.cursor()
        cur.execute(
            """INSERT INTO users (username, email, password_hash, role, plate_number, phone)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (username, email, password_hash, role, plate_number, phone),
        )
        mysql.connection.commit()
        user_id = cur.lastrowid
        cur.close()
        return user_id

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @staticmethod
    def update_profile(user_id, email, plate_number=None, phone=None, new_password=None):
        from app import mysql

        cur = mysql.connection.cursor()
        if new_password:
            password_hash = generate_password_hash(new_password)
            cur.execute(
                """UPDATE users SET email = %s, plate_number = %s, phone = %s,
                   password_hash = %s WHERE id = %s""",
                (email, plate_number, phone, password_hash, user_id),
            )
        else:
            cur.execute(
                "UPDATE users SET email = %s, plate_number = %s, phone = %s WHERE id = %s",
                (email, plate_number, phone, user_id),
            )
        mysql.connection.commit()
        cur.close()

    @staticmethod
    def get_all_drivers():
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE role = 'driver' ORDER BY created_at DESC")
        drivers = cur.fetchall()
        cur.close()
        return drivers


class Establishment:
    @staticmethod
    def get_all():
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM establishments WHERE is_active = TRUE ORDER BY id")
        establishments = cur.fetchall()
        cur.close()
        return establishments

    @staticmethod
    def get_by_id(est_id):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM establishments WHERE id = %s", (est_id,))
        est = cur.fetchone()
        cur.close()
        return est

    @staticmethod
    def update(est_id, name, location, est_type, esp_device_id=None):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            """UPDATE establishments
               SET name = %s, location = %s, type = %s, esp_device_id = %s
               WHERE id = %s""",
            (name, location, est_type, esp_device_id, est_id),
        )
        mysql.connection.commit()
        cur.close()

    @staticmethod
    def get_with_slot_counts():
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("""
            SELECT e.*,
                SUM(CASE WHEN ps.status = 'available' THEN 1 ELSE 0 END) as available_count,
                SUM(CASE WHEN ps.status = 'reserved' THEN 1 ELSE 0 END) as reserved_count,
                SUM(CASE WHEN ps.status = 'occupied' THEN 1 ELSE 0 END) as occupied_count
            FROM establishments e
            LEFT JOIN parking_slots ps ON e.id = ps.establishment_id
            WHERE e.is_active = TRUE
            GROUP BY e.id
            ORDER BY e.id
        """)
        data = cur.fetchall()
        cur.close()
        return data


class ParkingSlot:
    @staticmethod
    def get_by_establishment(est_id):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            "SELECT * FROM parking_slots WHERE establishment_id = %s ORDER BY slot_number",
            (est_id,),
        )
        slots = cur.fetchall()
        cur.close()
        return slots

    @staticmethod
    def get_by_id(slot_id):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM parking_slots WHERE id = %s", (slot_id,))
        slot = cur.fetchone()
        cur.close()
        return slot

    @staticmethod
    def update_status(slot_id, status):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            "UPDATE parking_slots SET status = %s WHERE id = %s",
            (status, slot_id),
        )
        mysql.connection.commit()
        cur.close()

    @staticmethod
    def update_vehicle_detected(slot_id, detected):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            "UPDATE parking_slots SET vehicle_detected = %s WHERE id = %s",
            (detected, slot_id),
        )
        mysql.connection.commit()
        cur.close()

    @staticmethod
    def get_all_with_establishment():
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("""
            SELECT ps.*, e.name as establishment_name, e.type as establishment_type
            FROM parking_slots ps
            JOIN establishments e ON ps.establishment_id = e.id
            ORDER BY ps.establishment_id, ps.slot_number
        """)
        slots = cur.fetchall()
        cur.close()
        return slots


class Reservation:
    @staticmethod
    def create(user_id, slot_id, establishment_id, amount):
        from app import mysql
        from config import Config

        reservation_code = f"RSV-{uuid.uuid4().hex[:12].upper()}"

        qr = qrcode.QRCode(version=1, box_size=10, border=4)
        qr.add_data(reservation_code)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white")

        qr_filename = f"{reservation_code}.png"
        qr_path = os.path.join(Config.QR_CODE_FOLDER, qr_filename)
        os.makedirs(Config.QR_CODE_FOLDER, exist_ok=True)
        qr_img.save(qr_path)

        cur = mysql.connection.cursor()
        cur.execute(
            """INSERT INTO reservations
               (user_id, slot_id, establishment_id, reservation_code, qr_code_path, amount_paid, total_fee, extra_fee)
               VALUES (%s, %s, %s, %s, %s, %s, %s, 0.00)""",
            (user_id, slot_id, establishment_id, reservation_code, qr_filename, amount, amount),
        )
        mysql.connection.commit()
        reservation_id = cur.lastrowid

        ParkingSlot.update_status(slot_id, "reserved")

        cur.execute(
            "UPDATE users SET wallet_balance = wallet_balance - %s WHERE id = %s",
            (amount, user_id),
        )
        mysql.connection.commit()

        cur.execute(
            """INSERT INTO wallet_transactions (user_id, type, amount, description, balance_after)
               VALUES (%s, 'deduction', %s, %s,
                       (SELECT wallet_balance FROM users WHERE id = %s))""",
            (user_id, amount, f"Reservation {reservation_code}", user_id),
        )
        mysql.connection.commit()
        cur.close()

        return reservation_id, reservation_code, qr_filename

    @staticmethod
    def get_by_code(code):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            """SELECT r.*, u.username, u.plate_number, e.name as establishment_name,
                      ps.slot_number
               FROM reservations r
               JOIN users u ON r.user_id = u.id
               JOIN establishments e ON r.establishment_id = e.id
               JOIN parking_slots ps ON r.slot_id = ps.id
               WHERE r.reservation_code = %s""",
            (code,),
        )
        reservation = cur.fetchone()
        cur.close()
        return reservation

    @staticmethod
    def get_by_user(user_id):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            """SELECT r.*, e.name as establishment_name, ps.slot_number
               FROM reservations r
               JOIN establishments e ON r.establishment_id = e.id
               JOIN parking_slots ps ON r.slot_id = ps.id
               WHERE r.user_id = %s
               ORDER BY r.reserved_at DESC""",
            (user_id,),
        )
        reservations = cur.fetchall()
        cur.close()
        return reservations

    @staticmethod
    def get_active():
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            """SELECT r.*, u.username, u.plate_number, e.name as establishment_name,
                      ps.slot_number
               FROM reservations r
               JOIN users u ON r.user_id = u.id
               JOIN establishments e ON r.establishment_id = e.id
               JOIN parking_slots ps ON r.slot_id = ps.id
               WHERE r.status = 'active'
               ORDER BY r.reserved_at DESC"""
        )
        reservations = cur.fetchall()
        cur.close()
        return reservations

    @staticmethod
    def get_all():
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            """SELECT r.*, u.username, u.plate_number, e.name as establishment_name,
                      ps.slot_number
               FROM reservations r
               JOIN users u ON r.user_id = u.id
               JOIN establishments e ON r.establishment_id = e.id
               JOIN parking_slots ps ON r.slot_id = ps.id
               ORDER BY r.reserved_at DESC"""
        )
        reservations = cur.fetchall()
        cur.close()
        return reservations

    @staticmethod
    def create_walkin(
        admin_user_id,
        slot_id,
        establishment_id,
        paid_amount,
    ):
        from app import mysql
        from config import Config

        reservation_code = f"WALKIN-{uuid.uuid4().hex[:10].upper()}"
        qr = qrcode.QRCode(version=1, box_size=10, border=4)
        qr.add_data(reservation_code)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white")

        qr_filename = f"{reservation_code}.png"
        qr_path = os.path.join(Config.QR_CODE_FOLDER, qr_filename)
        os.makedirs(Config.QR_CODE_FOLDER, exist_ok=True)
        qr_img.save(qr_path)

        cur = mysql.connection.cursor()
        cur.execute(
            """INSERT INTO reservations
               (user_id, slot_id, establishment_id, reservation_code, qr_code_path,
                status, amount_paid, total_fee, extra_fee, entered_at)
               VALUES (%s, %s, %s, %s, %s, 'active', %s, %s, 0.00, NULL)""",
            (
                admin_user_id, slot_id, establishment_id, reservation_code, qr_filename,
                paid_amount, paid_amount,
            ),
        )
        reservation_id = cur.lastrowid

        ParkingSlot.update_status(slot_id, "reserved")
        mysql.connection.commit()
        cur.close()
        return reservation_id, reservation_code, qr_filename

    @staticmethod
    def verify_and_enter(reservation_code):
        from app import mysql

        reservation = Reservation.get_by_code(reservation_code)
        if not reservation:
            return None, "Reservation not found"
        if reservation["status"] != "active":
            return None, f"Reservation is {reservation['status']}"

        cur = mysql.connection.cursor()
        cur.execute(
            "UPDATE reservations SET entered_at = NOW() WHERE id = %s",
            (reservation["id"],),
        )
        mysql.connection.commit()
        cur.close()

        return reservation, "Access granted"

    @staticmethod
    def process_exit_with_billing(reservation_code, hourly_rate, included_hours=1):
        from app import mysql

        reservation = Reservation.get_by_code(reservation_code)
        if not reservation:
            return {"success": False, "message": "Reservation not found"}
        if reservation["status"] != "active":
            return {"success": False, "message": f"Reservation is {reservation['status']}"}
        if not reservation.get("entered_at"):
            return {"success": False, "message": "Vehicle has not entered yet"}

        now = datetime.now()
        entered_at = reservation["entered_at"]
        parked_seconds = max(0, int((now - entered_at).total_seconds()))
        parked_hours = max(1, math.ceil(parked_seconds / 3600))

        total_fee = round(hourly_rate * parked_hours, 2)
        already_paid = float(reservation.get("amount_paid") or 0)
        additional_fee = round(max(0.0, total_fee - already_paid), 2)

        cur = mysql.connection.cursor()
        cur.execute("SELECT wallet_balance FROM users WHERE id = %s", (reservation["user_id"],))
        user_row = cur.fetchone()
        wallet_balance = float(user_row["wallet_balance"] if user_row else 0)

        additional_collected = additional_fee

        if additional_fee > wallet_balance:
            cur.close()
            return {
                "success": False,
                "message": "Insufficient wallet balance for exit fee",
                "parked_hours": parked_hours,
                "total_fee": total_fee,
                "additional_fee": additional_fee,
                "wallet_balance": wallet_balance,
            }

        if additional_fee > 0:
            cur.execute(
                "UPDATE users SET wallet_balance = wallet_balance - %s WHERE id = %s",
                (additional_fee, reservation["user_id"]),
            )
            cur.execute(
                """INSERT INTO wallet_transactions (user_id, type, amount, description, balance_after)
                   VALUES (%s, 'deduction', %s, %s,
                           (SELECT wallet_balance FROM users WHERE id = %s))""",
                (
                    reservation["user_id"],
                    additional_fee,
                    f"Overtime fee for {reservation['reservation_code']} ({parked_hours}h)",
                    reservation["user_id"],
                ),
            )

        cur.execute(
            """UPDATE reservations
               SET status = 'completed',
                   exited_at = NOW(),
                   amount_paid = %s,
                   parking_hours = %s,
                   total_fee = %s,
                   extra_fee = %s
               WHERE id = %s""",
            (total_fee, parked_hours, total_fee, additional_collected, reservation["id"]),
        )

        ParkingSlot.update_status(reservation["slot_id"], "available")
        ParkingSlot.update_vehicle_detected(reservation["slot_id"], False)

        mysql.connection.commit()

        cur.execute("SELECT wallet_balance FROM users WHERE id = %s", (reservation["user_id"],))
        balance_after_row = cur.fetchone()
        balance_after = float(balance_after_row["wallet_balance"] if balance_after_row else 0)
        cur.close()

        return {
            "success": True,
            "message": "Exit approved",
            "parked_hours": parked_hours,
            "total_fee": total_fee,
            "additional_fee": additional_fee,
            "wallet_balance": balance_after,
            "reservation": reservation,
        }

    @staticmethod
    def complete(reservation_id):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            "SELECT * FROM reservations WHERE id = %s", (reservation_id,)
        )
        reservation = cur.fetchone()
        if reservation:
            cur.execute(
                "UPDATE reservations SET status = 'completed', exited_at = NOW() WHERE id = %s",
                (reservation_id,),
            )
            ParkingSlot.update_status(reservation["slot_id"], "available")
            ParkingSlot.update_vehicle_detected(reservation["slot_id"], False)
            mysql.connection.commit()
        cur.close()
        return reservation

    @staticmethod
    def cancel(reservation_id):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM reservations WHERE id = %s", (reservation_id,))
        reservation = cur.fetchone()
        if reservation and reservation["status"] == "active":
            cur.execute(
                "UPDATE reservations SET status = 'cancelled' WHERE id = %s",
                (reservation_id,),
            )
            ParkingSlot.update_status(reservation["slot_id"], "available")

            cur.execute(
                "UPDATE users SET wallet_balance = wallet_balance + %s WHERE id = %s",
                (reservation["amount_paid"], reservation["user_id"]),
            )
            cur.execute(
                """INSERT INTO wallet_transactions (user_id, type, amount, description, balance_after)
                   VALUES (%s, 'refund', %s, %s,
                           (SELECT wallet_balance FROM users WHERE id = %s))""",
                (
                    reservation["user_id"],
                    reservation["amount_paid"],
                    f"Refund for {reservation['reservation_code']}",
                    reservation["user_id"],
                ),
            )
            mysql.connection.commit()
        cur.close()
        return reservation


class WalletTransaction:
    @staticmethod
    def get_by_user(user_id):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            "SELECT * FROM wallet_transactions WHERE user_id = %s ORDER BY created_at DESC",
            (user_id,),
        )
        transactions = cur.fetchall()
        cur.close()
        return transactions

    @staticmethod
    def topup(user_id, amount):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            "UPDATE users SET wallet_balance = wallet_balance + %s WHERE id = %s",
            (amount, user_id),
        )
        cur.execute(
            """INSERT INTO wallet_transactions (user_id, type, amount, description, balance_after)
               VALUES (%s, 'topup', %s, 'Wallet top-up',
                       (SELECT wallet_balance FROM users WHERE id = %s))""",
            (user_id, amount, user_id),
        )
        mysql.connection.commit()
        cur.close()


class GateEvent:
    @staticmethod
    def log(establishment_id, gate_type, event_type, reservation_id=None, details=None):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            """INSERT INTO gate_events
               (establishment_id, gate_type, event_type, reservation_id, details)
               VALUES (%s, %s, %s, %s, %s)""",
            (establishment_id, gate_type, event_type, reservation_id, details),
        )
        mysql.connection.commit()
        cur.close()

    @staticmethod
    def get_recent(limit=50):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            """SELECT ge.*, e.name as establishment_name
               FROM gate_events ge
               JOIN establishments e ON ge.establishment_id = e.id
               ORDER BY ge.created_at DESC LIMIT %s""",
            (limit,),
        )
        events = cur.fetchall()
        cur.close()
        return events


class Device:
    @staticmethod
    def seed_four_controllers_cursor(cur):
        """Ensure rows ``devices.id`` 1–4 exist (one ESP32 per establishment). Call with an open cursor; caller commits."""
        cur.execute(
            "DELETE FROM devices WHERE name IN ('ESP32 Unit 1', 'ESP32 Unit 2')"
        )
        for dev_id, name, desc, est in (
            (1, "ESP32 Building A", "Building A only", "1"),
            (2, "ESP32 Building B", "Building B only", "2"),
            (3, "ESP32 Building C", "Building C only", "3"),
            (4, "ESP32 Street", "Side Street parking only", "4"),
        ):
            cur.execute(
                """INSERT INTO devices (id, name, description, establishments_managed)
                   VALUES (%s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE
                     name = VALUES(name),
                     description = VALUES(description),
                     establishments_managed = VALUES(establishments_managed)""",
                (dev_id, name, desc, est),
            )

    @staticmethod
    def get_all():
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM devices ORDER BY id")
        devices = cur.fetchall()
        cur.close()
        return devices

    @staticmethod
    def get_by_id(device_id):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM devices WHERE id = %s", (device_id,))
        device = cur.fetchone()
        cur.close()
        return device

    @staticmethod
    def update_ip(device_id, ip_address):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            "UPDATE devices SET ip_address = %s WHERE id = %s",
            (ip_address, device_id),
        )
        mysql.connection.commit()
        cur.close()

    @staticmethod
    def update_online_status(device_id, is_online):
        from app import mysql

        cur = mysql.connection.cursor()
        if is_online:
            cur.execute(
                "UPDATE devices SET is_online = TRUE, last_seen = NOW() WHERE id = %s",
                (device_id,),
            )
        else:
            cur.execute(
                "UPDATE devices SET is_online = FALSE WHERE id = %s",
                (device_id,),
            )
        mysql.connection.commit()
        cur.close()

    @staticmethod
    def heartbeat(device_id):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            "UPDATE devices SET is_online = TRUE, last_seen = NOW() WHERE id = %s",
            (device_id,),
        )
        mysql.connection.commit()
        cur.close()

    @staticmethod
    def ping(ip_address):
        """Try to reach the ESP32 MicroPython health endpoint (HTTP GET path containing /ping, port 80)."""
        import urllib.request
        import urllib.error

        try:
            url = f"http://{ip_address}/ping"
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=3) as resp:
                return resp.status == 200
        except Exception:
            return False

    @staticmethod
    def get_with_establishments():
        from app import mysql

        devices = Device.get_all()
        result = []
        for dev in devices:
            est_ids = [int(x.strip()) for x in dev["establishments_managed"].split(",") if x.strip()]
            est_names = []
            cur = mysql.connection.cursor()
            for eid in est_ids:
                cur.execute("SELECT name FROM establishments WHERE id = %s", (eid,))
                row = cur.fetchone()
                if row:
                    est_names.append(row["name"])
            cur.close()
            dev_copy = dict(dev)
            dev_copy["establishment_names"] = est_names
            dev_copy["establishment_ids"] = est_ids
            result.append(dev_copy)
        return result

    @staticmethod
    def get_for_establishment_id(establishment_id, devices_with_est=None):
        """Return the device dict (with establishment_names) that manages this establishment, or None.

        Pass ``devices_with_est`` from ``Device.get_with_establishments()`` when resolving many rows
        to avoid repeated database work.
        """
        eid = int(establishment_id)
        devs = devices_with_est if devices_with_est is not None else Device.get_with_establishments()
        for d in devs:
            if eid in d.get("establishment_ids", []):
                return d
        return None


class SystemLog:
    @staticmethod
    def add(level, source, message):
        from app import mysql

        try:
            cur = mysql.connection.cursor()
            cur.execute(
                "INSERT INTO system_logs (level, source, message) VALUES (%s, %s, %s)",
                (level, source, message),
            )
            mysql.connection.commit()
            cur.close()
        except Exception:
            pass

    @staticmethod
    def get_recent(limit=100):
        from app import mysql

        cur = mysql.connection.cursor()
        cur.execute(
            "SELECT * FROM system_logs ORDER BY created_at DESC LIMIT %s", (limit,)
        )
        logs = cur.fetchall()
        cur.close()
        return logs

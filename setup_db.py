"""
Database Setup Script
Run this once to initialize the database and create the admin account.

Usage:
    python setup_db.py

Prerequisites:
    - XAMPP MySQL must be running
    - Update config.py with your MySQL credentials if needed
"""

import MySQLdb
from werkzeug.security import generate_password_hash

MYSQL_HOST = "localhost"
MYSQL_USER = "root"
MYSQL_PASSWORD = ""

print("=" * 50)
print("  Smart Parking System - Database Setup")
print("=" * 50)


def setup():
    # Connect without specifying a database first
    conn = MySQLdb.connect(host=MYSQL_HOST, user=MYSQL_USER, passwd=MYSQL_PASSWORD)
    cur = conn.cursor()

    print("\n[1/4] Creating database...")
    cur.execute("CREATE DATABASE IF NOT EXISTS smart_parking")
    cur.execute("USE smart_parking")
    print("  Database 'smart_parking' ready.")

    print("\n[2/4] Creating tables...")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(80) NOT NULL UNIQUE,
            email VARCHAR(120) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL,
            role ENUM('admin', 'driver') NOT NULL DEFAULT 'driver',
            wallet_balance DECIMAL(10, 2) NOT NULL DEFAULT 200.00,
            plate_number VARCHAR(20) DEFAULT NULL,
            phone VARCHAR(20) DEFAULT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active BOOLEAN DEFAULT TRUE
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS establishments (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            location VARCHAR(200) NOT NULL,
            type ENUM('building', 'street') NOT NULL DEFAULT 'building',
            total_slots INT NOT NULL DEFAULT 4,
            esp_device_id VARCHAR(50) UNIQUE,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS parking_slots (
            id INT AUTO_INCREMENT PRIMARY KEY,
            establishment_id INT NOT NULL,
            slot_number INT NOT NULL,
            status ENUM('available', 'reserved', 'occupied') NOT NULL DEFAULT 'available',
            sensor_id VARCHAR(50),
            servo_id VARCHAR(50),
            vehicle_detected BOOLEAN DEFAULT FALSE,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (establishment_id) REFERENCES establishments(id) ON DELETE CASCADE,
            UNIQUE KEY unique_slot (establishment_id, slot_number)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS reservations (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            slot_id INT NOT NULL,
            establishment_id INT NOT NULL,
            reservation_code VARCHAR(100) NOT NULL UNIQUE,
            qr_code_path VARCHAR(255),
            status ENUM('active', 'completed', 'cancelled', 'expired') NOT NULL DEFAULT 'active',
            amount_paid DECIMAL(10, 2) NOT NULL DEFAULT 50.00,
            parking_hours INT DEFAULT NULL,
            total_fee DECIMAL(10, 2) NOT NULL DEFAULT 50.00,
            extra_fee DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
            reserved_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            entered_at TIMESTAMP NULL,
            exited_at TIMESTAMP NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (slot_id) REFERENCES parking_slots(id) ON DELETE CASCADE,
            FOREIGN KEY (establishment_id) REFERENCES establishments(id) ON DELETE CASCADE
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS wallet_transactions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            type ENUM('topup', 'deduction', 'refund') NOT NULL,
            amount DECIMAL(10, 2) NOT NULL,
            description VARCHAR(255),
            balance_after DECIMAL(10, 2) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS gate_events (
            id INT AUTO_INCREMENT PRIMARY KEY,
            establishment_id INT NOT NULL,
            gate_type ENUM('entrance', 'exit') NOT NULL,
            event_type ENUM('open', 'close', 'scan_success', 'scan_fail') NOT NULL,
            reservation_id INT DEFAULT NULL,
            details VARCHAR(255),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (establishment_id) REFERENCES establishments(id) ON DELETE CASCADE,
            FOREIGN KEY (reservation_id) REFERENCES reservations(id) ON DELETE SET NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS system_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            level ENUM('info', 'warning', 'error') NOT NULL DEFAULT 'info',
            source VARCHAR(50),
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS devices (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            ip_address VARCHAR(45) DEFAULT NULL,
            description VARCHAR(255) DEFAULT NULL,
            establishments_managed VARCHAR(255) NOT NULL,
            is_online BOOLEAN DEFAULT FALSE,
            last_seen TIMESTAMP NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS app_settings (
            `key` VARCHAR(100) PRIMARY KEY,
            `value` VARCHAR(255) NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        )
    """)
    print("  All tables created.")

    print("\n[3/4] Seeding data...")

    # Admin account
    admin_hash = generate_password_hash("admin123")
    try:
        cur.execute(
            """INSERT INTO users (username, email, password_hash, role, wallet_balance)
               VALUES (%s, %s, %s, 'admin', 0.00)""",
            ("admin", "admin@smartparking.com", admin_hash),
        )
        print("  Admin account created (username: admin, password: admin123)")
    except MySQLdb.IntegrityError:
        print("  Admin account already exists.")

    # Demo driver account
    driver_hash = generate_password_hash("driver123")
    try:
        cur.execute(
            """INSERT INTO users (username, email, password_hash, role, wallet_balance, plate_number, phone)
               VALUES (%s, %s, %s, 'driver', 200.00, %s, %s)""",
            ("driver1", "driver1@email.com", driver_hash, "ABC-1234", "0917-123-4567"),
        )
        print("  Demo driver account created (username: driver1, password: driver123)")
    except MySQLdb.IntegrityError:
        print("  Demo driver account already exists.")

    # Remove duplicate establishments (same name) — keep lowest id; CASCADE cleans extra slots
    cur.execute(
        """
        DELETE e1 FROM establishments e1
        INNER JOIN establishments e2 ON e1.name = e2.name AND e1.id > e2.id
        """
    )

    # Establishments — one dedicated ESP32 each (esp_device_id is a label for admins)
    establishments = [
        ("Building A Parking", "Main Street, Block A", "building", "ESP32_BLDG_A"),
        ("Building B Parking", "Commerce Ave, Block B", "building", "ESP32_BLDG_B"),
        ("Building C Parking", "Tech Park, Block C", "building", "ESP32_BLDG_C"),
        ("Side Street Parking", "5th Avenue Side Street", "street", "ESP32_STREET"),
    ]

    for name, location, est_type, esp_label in establishments:
        cur.execute("SELECT id FROM establishments WHERE name = %s", (name,))
        if not cur.fetchone():
            cur.execute(
                """INSERT INTO establishments (name, location, type, total_slots, esp_device_id)
                   VALUES (%s, %s, %s, 4, %s)""",
                (name, location, est_type, esp_label),
            )
        else:
            cur.execute(
                """UPDATE establishments SET esp_device_id = %s WHERE name = %s""",
                (esp_label, name),
            )

    # Parking slots (4 per establishment)
    # Sensor/servo IDs use establishment prefix for clarity
    est_prefixes = {
        "Building A Parking": "BLDG_A",
        "Building B Parking": "BLDG_B",
        "Building C Parking": "BLDG_C",
        "Side Street Parking": "STREET",
    }
    cur.execute("SELECT id, name FROM establishments")
    ests = cur.fetchall()
    for est_id, est_name in ests:
        prefix = est_prefixes.get(est_name, f"EST_{est_id}")
        for slot_num in range(1, 5):
            try:
                cur.execute(
                    """INSERT INTO parking_slots
                       (establishment_id, slot_number, status, sensor_id, servo_id)
                       VALUES (%s, %s, 'available', %s, %s)""",
                    (est_id, slot_num, f"{prefix}_SENS_{slot_num}", f"{prefix}_SERVO_{slot_num}"),
                )
            except MySQLdb.IntegrityError:
                pass

    # Clean up duplicate devices from previous runs
    cur.execute("""
        DELETE d1 FROM devices d1
        INNER JOIN devices d2
        WHERE d1.id > d2.id AND d1.name = d2.name
    """)

    # Legacy 2-board layout
    cur.execute(
        "DELETE FROM devices WHERE name IN ('ESP32 Unit 1', 'ESP32 Unit 2')"
    )

    # One ESP32 per establishment — firmware DEVICE_ID must match devices.id (1–4)
    devices = [
        (1, "ESP32 Building A", "Building A only", "1"),
        (2, "ESP32 Building B", "Building B only", "2"),
        (3, "ESP32 Building C", "Building C only", "3"),
        (4, "ESP32 Street", "Side Street parking only", "4"),
    ]
    for dev_id, dev_name, desc, est_ids in devices:
        cur.execute(
            """INSERT INTO devices (id, name, description, establishments_managed)
               VALUES (%s, %s, %s, %s)
               ON DUPLICATE KEY UPDATE
                 name = VALUES(name),
                 description = VALUES(description),
                 establishments_managed = VALUES(establishments_managed)""",
            (dev_id, dev_name, desc, est_ids),
        )

    # QR scanner default config
    cur.execute(
        """INSERT INTO app_settings (`key`, `value`) VALUES
           ('scanner_establishment_id', '1'),
           ('scanner_gate_mode', 'entrance')
           ON DUPLICATE KEY UPDATE `value` = VALUES(`value`)"""
    )

    conn.commit()
    print("  Seed data inserted (4 establishments, 16 slots, 4 ESP32 devices).")

    print("\n[4/4] Verifying setup...")
    cur.execute("SELECT COUNT(*) FROM users")
    print(f"  Users: {cur.fetchone()[0]}")
    cur.execute("SELECT COUNT(*) FROM establishments")
    print(f"  Establishments: {cur.fetchone()[0]}")
    cur.execute("SELECT COUNT(*) FROM parking_slots")
    print(f"  Parking Slots: {cur.fetchone()[0]}")
    cur.execute("SELECT COUNT(*) FROM devices")
    print(f"  ESP32 Devices: {cur.fetchone()[0]}")

    cur.close()
    conn.close()

    print("\n" + "=" * 50)
    print("  Setup complete!")
    print("  Run the server with: python app.py")
    print("=" * 50)


if __name__ == "__main__":
    setup()

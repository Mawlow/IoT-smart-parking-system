-- Smart Parking System Database Schema
-- Run this in phpMyAdmin or MySQL CLI via XAMPP

CREATE DATABASE IF NOT EXISTS smart_parking;
USE smart_parking;

-- Users table (both admin and driver)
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
);

-- Establishments (parking areas)
CREATE TABLE IF NOT EXISTS establishments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    location VARCHAR(200) NOT NULL,
    type ENUM('building', 'street') NOT NULL DEFAULT 'building',
    total_slots INT NOT NULL DEFAULT 4,
    esp_device_id VARCHAR(50) UNIQUE,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Parking slots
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
);

-- Reservations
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
);

-- Wallet transactions
CREATE TABLE IF NOT EXISTS wallet_transactions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    type ENUM('topup', 'deduction', 'refund') NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    description VARCHAR(255),
    balance_after DECIMAL(10, 2) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Gate events log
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
);

-- System logs
CREATE TABLE IF NOT EXISTS system_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    level ENUM('info', 'warning', 'error') NOT NULL DEFAULT 'info',
    source VARCHAR(50),
    message TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ESP32 Devices (2 units, each managing 2 establishments)
CREATE TABLE IF NOT EXISTS devices (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    ip_address VARCHAR(45) DEFAULT NULL,
    description VARCHAR(255) DEFAULT NULL,
    establishments_managed VARCHAR(255) NOT NULL,
    is_online BOOLEAN DEFAULT FALSE,
    last_seen TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- App settings (scanner defaults and other key-value configs)
CREATE TABLE IF NOT EXISTS app_settings (
    `key` VARCHAR(100) PRIMARY KEY,
    `value` VARCHAR(255) NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

-- ============================================================
-- SEED DATA
-- ============================================================

-- Default admin account (password: admin123)
INSERT INTO users (username, email, password_hash, role, wallet_balance) VALUES
('admin', 'admin@smartparking.com', 'scrypt:32768:8:1$salt$hash_placeholder', 'admin', 0.00);

-- 4 Establishments: 3 Buildings + 1 Street (one dedicated ESP32 each)
INSERT INTO establishments (name, location, type, total_slots, esp_device_id) VALUES
('Building A Parking', 'Main Street, Block A', 'building', 4, 'ESP32_BLDG_A'),
('Building B Parking', 'Commerce Ave, Block B', 'building', 4, 'ESP32_BLDG_B'),
('Building C Parking', 'Tech Park, Block C', 'building', 4, 'ESP32_BLDG_C'),
('Side Street Parking', '5th Avenue Side Street', 'street', 4, 'ESP32_STREET');

-- 4 slots per establishment = 16 total slots
INSERT INTO parking_slots (establishment_id, slot_number, status, sensor_id, servo_id) VALUES
-- Building A
(1, 1, 'available', 'BLDG_A_SENS_1', 'BLDG_A_SERVO_1'),
(1, 2, 'available', 'BLDG_A_SENS_2', 'BLDG_A_SERVO_2'),
(1, 3, 'available', 'BLDG_A_SENS_3', 'BLDG_A_SERVO_3'),
(1, 4, 'available', 'BLDG_A_SENS_4', 'BLDG_A_SERVO_4'),
-- Building B
(2, 1, 'available', 'BLDG_B_SENS_1', 'BLDG_B_SERVO_1'),
(2, 2, 'available', 'BLDG_B_SENS_2', 'BLDG_B_SERVO_2'),
(2, 3, 'available', 'BLDG_B_SENS_3', 'BLDG_B_SERVO_3'),
(2, 4, 'available', 'BLDG_B_SENS_4', 'BLDG_B_SERVO_4'),
-- Building C
(3, 1, 'available', 'BLDG_C_SENS_1', 'BLDG_C_SERVO_1'),
(3, 2, 'available', 'BLDG_C_SENS_2', 'BLDG_C_SERVO_2'),
(3, 3, 'available', 'BLDG_C_SENS_3', 'BLDG_C_SERVO_3'),
(3, 4, 'available', 'BLDG_C_SENS_4', 'BLDG_C_SERVO_4'),
-- Street Parking
(4, 1, 'available', 'STREET_SENS_1', 'STREET_SERVO_1'),
(4, 2, 'available', 'STREET_SENS_2', 'STREET_SERVO_2'),
(4, 3, 'available', 'STREET_SENS_3', 'STREET_SERVO_3'),
(4, 4, 'available', 'STREET_SENS_4', 'STREET_SERVO_4');

-- 4 ESP32 devices (id matches firmware DEVICE_ID)
INSERT INTO devices (id, name, description, establishments_managed) VALUES
(1, 'ESP32 Building A', 'Building A only', '1'),
(2, 'ESP32 Building B', 'Building B only', '2'),
(3, 'ESP32 Building C', 'Building C only', '3'),
(4, 'ESP32 Street', 'Side Street parking only', '4');

-- Scanner defaults
INSERT INTO app_settings (`key`, `value`) VALUES
('scanner_establishment_id', '1'),
('scanner_gate_mode', 'entrance');

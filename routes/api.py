import threading
from flask import Blueprint, request, jsonify
from models import (
    ParkingSlot, Reservation, Establishment,
    GateEvent, SystemLog, Device,
)
from app import socketio

api_bp = Blueprint("api", __name__)

# In-memory gate command queue: { establishment_id: [{"gate": "entrance"|"exit", ...}, ...] }
_gate_queue = {}
_gate_lock = threading.Lock()


def queue_gate_command(establishment_id, gate_type):
    """Always use int keys so JSON/scanner ints match ESP32 poll pops."""
    eid = int(establishment_id)
    with _gate_lock:
        _gate_queue.setdefault(eid, []).append({"gate": gate_type})


def pop_gate_commands(establishment_id):
    eid = int(establishment_id)
    with _gate_lock:
        cmds = _gate_queue.pop(eid, [])
    return cmds


def _json_bool(value):
    """Coerce JSON / form values to bool (handles true/false, 1/0, \"true\")."""
    if value is True or value is False:
        return bool(value)
    if isinstance(value, (int, float)):
        return bool(int(value))
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return False


def _safe_emit(event, data):
    """Emit SocketIO event without crashing when running under app.run() instead of socketio.run()."""
    try:
        if socketio is not None:
            socketio.emit(event, data)
    except Exception:
        pass


# ── Slot Status Updates (called by ESP32 devices) ───────────────────────
@api_bp.route("/slot/update", methods=["POST"])
def update_slot():
    """
    ESP32 posts slot occupancy (AB224 reed on each slot; same JSON shape as legacy ultrasonic).
    Expected JSON: { "sensor_id": "BLDG_A_SENS_1", "vehicle_detected": true }
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400

    sensor_id = data.get("sensor_id")
    vehicle_detected = _json_bool(data.get("vehicle_detected", False))

    if not sensor_id:
        return jsonify({"error": "sensor_id is required"}), 400

    from app import mysql

    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM parking_slots WHERE sensor_id = %s", (sensor_id,))
    slot = cur.fetchone()

    if not slot:
        cur.close()
        return jsonify({"error": "Sensor not found"}), 404

    ParkingSlot.update_vehicle_detected(slot["id"], vehicle_detected)

    cur.execute("SELECT status FROM parking_slots WHERE id = %s", (slot["id"],))
    status_row = cur.fetchone()
    current_status = status_row["status"] if status_row else slot["status"]

    new_status = current_status
    if vehicle_detected and current_status == "reserved":
        ParkingSlot.update_status(slot["id"], "occupied")
        new_status = "occupied"
        SystemLog.add("info", "sensor", f"Vehicle parked at slot {sensor_id}, status -> occupied")
    elif vehicle_detected and current_status == "available":
        # Rare: slot row not yet "reserved" but an active reservation exists (timing / manual DB edit)
        cur.execute(
            "SELECT COUNT(*) AS cnt FROM reservations WHERE slot_id = %s AND status = 'active'",
            (slot["id"],),
        )
        cnt_row = cur.fetchone()
        if cnt_row and int(cnt_row.get("cnt", 0) or 0) > 0:
            ParkingSlot.update_status(slot["id"], "occupied")
            new_status = "occupied"
            SystemLog.add("info", "sensor", f"Slot {sensor_id} -> occupied (active reservation on slot)")
    elif not vehicle_detected and current_status == "occupied":
        SystemLog.add(
            "info",
            "sensor",
            f"Vehicle left slot {sensor_id}. Waiting for exit QR scan to complete billing.",
        )

    cur.close()

    _safe_emit("slot_update", {
        "slot_id": slot["id"],
        "establishment_id": slot["establishment_id"],
        "slot_number": slot["slot_number"],
        "vehicle_detected": vehicle_detected,
        "status": new_status,
    })

    return jsonify({"success": True, "slot_id": slot["id"]})


# ── Get All Slot Statuses ───────────────────────────────────────────────
@api_bp.route("/slots", methods=["GET"])
def get_all_slots():
    slots = ParkingSlot.get_all_with_establishment()
    result = []
    for s in slots:
        result.append({
            "id": s["id"],
            "establishment_id": s["establishment_id"],
            "establishment_name": s["establishment_name"],
            "slot_number": s["slot_number"],
            "status": s["status"],
            "vehicle_detected": bool(s["vehicle_detected"]),
            "sensor_id": s["sensor_id"],
        })
    return jsonify(result)


# ── Get Slots for Specific Establishment ────────────────────────────────
@api_bp.route("/slots/<int:est_id>", methods=["GET"])
def get_establishment_slots(est_id):
    slots = ParkingSlot.get_by_establishment(est_id)
    result = []
    for s in slots:
        result.append({
            "id": s["id"],
            "slot_number": s["slot_number"],
            "status": s["status"],
            "vehicle_detected": bool(s["vehicle_detected"]),
            "sensor_id": s["sensor_id"],
        })
    return jsonify(result)


# ── QR Code Verification (called by QR scanner at entrance) ────────────
@api_bp.route("/qr/verify", methods=["POST"])
def verify_qr():
    """
    USB QR scanner sends scanned code for verification.
    Expected JSON: { "code": "RSV-XXXXXXXXXXXX", "establishment_id": 1 }
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400

    code = data.get("code", "").strip()
    establishment_id = data.get("establishment_id")
    gate = data.get("gate", "entrance").strip().lower()

    if not code:
        return jsonify({"error": "QR code is required"}), 400

    if gate not in ("entrance", "exit"):
        return jsonify({"error": "gate must be 'entrance' or 'exit'"}), 400

    reservation = Reservation.get_by_code(code)

    if not reservation:
        GateEvent.log(establishment_id or 0, gate, "scan_fail", details=f"Unknown code: {code}")
        SystemLog.add("warning", "qr_scanner", f"Invalid QR scanned: {code}")
        _safe_emit("gate_event", {
            "type": "scan_fail",
            "establishment_id": establishment_id,
            "message": f"Invalid QR code scanned",
        })
        return jsonify({"valid": False, "message": "Invalid reservation code"}), 404

    if reservation["status"] != "active":
        GateEvent.log(
            reservation["establishment_id"], gate, "scan_fail",
            reservation_id=reservation["id"],
            details=f"Reservation {reservation['status']}",
        )
        return jsonify({
            "valid": False,
            "message": f"Reservation is {reservation['status']}",
        }), 400

    if establishment_id is not None and establishment_id != "" and int(reservation["establishment_id"]) != int(
        establishment_id
    ):
        GateEvent.log(
            establishment_id, "entrance", "scan_fail",
            reservation_id=reservation["id"],
            details="Wrong establishment",
        )
        return jsonify({
            "valid": False,
            "message": "This reservation is for a different parking area",
        }), 400

    if gate == "entrance":
        if reservation.get("entered_at"):
            GateEvent.log(
                reservation["establishment_id"], "entrance", "scan_fail",
                reservation_id=reservation["id"],
                details="QR code already used for entry",
            )
            SystemLog.add("warning", "qr_scanner", f"Reused entry QR denied: {code}")
            return jsonify({
                "valid": False,
                "message": "This QR code was already used for entry.",
            }), 400

        reservation_data, message = Reservation.verify_and_enter(code)

        queue_gate_command(reservation["establishment_id"], "entrance")

        GateEvent.log(
            reservation["establishment_id"], "entrance", "scan_success",
            reservation_id=reservation["id"],
            details=f"Access granted to {reservation['username']}",
        )
        SystemLog.add(
            "info", "qr_scanner",
            f"Entrance granted: {reservation['username']} at {reservation['establishment_name']}, Slot {reservation['slot_number']}",
        )

        _safe_emit("gate_event", {
            "type": "scan_success",
            "establishment_id": reservation["establishment_id"],
            "message": f"Entrance opened for {reservation['username']}",
            "slot_number": reservation["slot_number"],
        })
        _safe_emit("slot_update", {
            "slot_id": reservation["slot_id"],
            "establishment_id": reservation["establishment_id"],
            "slot_number": reservation["slot_number"],
            "status": "reserved",
            "vehicle_detected": False,
        })

        return jsonify({
            "valid": True,
            "message": "Entrance access granted",
            "reservation": {
                "code": reservation["reservation_code"],
                "username": reservation["username"],
                "plate_number": reservation["plate_number"],
                "slot_number": reservation["slot_number"],
                "establishment": reservation["establishment_name"],
            },
            "action": "open_gate",
        })

    # Exit QR flow with hourly billing
    if not reservation.get("entered_at"):
        return jsonify({
            "valid": False,
            "message": "Vehicle has not entered yet. Cannot process exit.",
        }), 400

    from config import Config
    billing = Reservation.process_exit_with_billing(
        code, Config.HOURLY_RATE, Config.INCLUDED_HOURS
    )

    if not billing["success"]:
        GateEvent.log(
            reservation["establishment_id"], "exit", "scan_fail",
            reservation_id=reservation["id"],
            details=billing.get("message"),
        )
        return jsonify({
            "valid": False,
            "message": billing.get("message", "Exit denied"),
            "billing": {
                "parked_hours": billing.get("parked_hours"),
                "total_fee": billing.get("total_fee"),
                "additional_fee": billing.get("additional_fee"),
                "wallet_balance": billing.get("wallet_balance"),
            },
        }), 400

    GateEvent.log(
        reservation["establishment_id"], "exit", "scan_success",
        reservation_id=reservation["id"],
        details=f"Exit granted to {reservation['username']}",
    )
    SystemLog.add(
        "info", "qr_scanner",
        f"Exit granted: {reservation['username']} ({billing['parked_hours']}h, total ₱{billing['total_fee']:.2f})",
    )

    _safe_emit("gate_event", {
        "type": "exit_scan_success",
        "establishment_id": reservation["establishment_id"],
        "message": f"Exit opened for {reservation['username']}",
        "slot_number": reservation["slot_number"],
    })
    _safe_emit("slot_update", {
        "slot_id": reservation["slot_id"],
        "establishment_id": reservation["establishment_id"],
        "slot_number": reservation["slot_number"],
        "status": "available",
        "vehicle_detected": False,
    })

    return jsonify({
        "valid": True,
        "message": "Exit access granted",
        "reservation": {
            "code": reservation["reservation_code"],
            "username": reservation["username"],
            "plate_number": reservation["plate_number"],
            "slot_number": reservation["slot_number"],
            "establishment": reservation["establishment_name"],
        },
        "billing": {
            "parked_hours": billing["parked_hours"],
            "hourly_rate": Config.HOURLY_RATE,
            "total_fee": billing["total_fee"],
            "additional_fee": billing["additional_fee"],
            "wallet_balance": billing["wallet_balance"],
            "payment_mode": "wallet",
        },
        "action": "open_exit_gate",
    })


# ── Exit Gate Detection (called by ESP32 exit sensor) ──────────────────
@api_bp.route("/gate/exit", methods=["POST"])
def exit_gate():
    """
    Building ESP32: HC-SR04 exit lane saw a vehicle; open exit gate / billing side effects.
    Expected JSON: { "establishment_id": 1 } (establishment id, not device id)
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400

    establishment_id = data.get("establishment_id")
    if not establishment_id:
        return jsonify({"error": "establishment_id is required"}), 400

    GateEvent.log(establishment_id, "exit", "open", details="Vehicle detected at exit (HC-SR04)")
    SystemLog.add("info", "exit_gate", f"Exit gate opened at establishment {establishment_id} (ultrasonic)")

    _safe_emit("gate_event", {
        "type": "exit_open",
        "establishment_id": establishment_id,
        "message": "Exit gate opened - vehicle leaving",
    })

    return jsonify({"success": True, "action": "open_exit_gate"})


# ── Reservation Handling ────────────────────────────────────────────────
@api_bp.route("/reservation/<int:res_id>", methods=["GET"])
def get_reservation(res_id):
    from app import mysql

    cur = mysql.connection.cursor()
    cur.execute(
        """SELECT r.*, u.username, e.name as establishment_name, ps.slot_number
           FROM reservations r
           JOIN users u ON r.user_id = u.id
           JOIN establishments e ON r.establishment_id = e.id
           JOIN parking_slots ps ON r.slot_id = ps.id
           WHERE r.id = %s""",
        (res_id,),
    )
    reservation = cur.fetchone()
    cur.close()

    if not reservation:
        return jsonify({"error": "Reservation not found"}), 404

    return jsonify({
        "id": reservation["id"],
        "code": reservation["reservation_code"],
        "username": reservation["username"],
        "establishment": reservation["establishment_name"],
        "slot_number": reservation["slot_number"],
        "status": reservation["status"],
        "reserved_at": str(reservation["reserved_at"]),
    })


# ── Establishments List ─────────────────────────────────────────────────
@api_bp.route("/establishments", methods=["GET"])
def get_establishments():
    establishments = Establishment.get_with_slot_counts()
    result = []
    for e in establishments:
        result.append({
            "id": e["id"],
            "name": e["name"],
            "location": e["location"],
            "type": e["type"],
            "total_slots": e["total_slots"],
            "available": int(e["available_count"] or 0),
            "reserved": int(e["reserved_count"] or 0),
            "occupied": int(e["occupied_count"] or 0),
        })
    return jsonify(result)


# ── Device Heartbeat (called by ESP32 periodically) ────────────────────
@api_bp.route("/device/heartbeat", methods=["POST"])
def device_heartbeat():
    """
    ESP32 sends periodic heartbeat (also sent implicitly on hardware command polls).
    Expected JSON: { "device_id": 1 } … { "device_id": 4 } matching `devices.id`.
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400

    device_id = data.get("device_id")
    if not device_id:
        return jsonify({"error": "device_id is required"}), 400

    Device.heartbeat(device_id)
    _safe_emit("device_status", {"device_id": device_id, "is_online": True})
    return jsonify({"success": True})


# ── Device Status ───────────────────────────────────────────────────────
@api_bp.route("/devices", methods=["GET"])
def get_devices():
    devices = Device.get_all()
    result = []
    for d in devices:
        result.append({
            "id": d["id"],
            "name": d["name"],
            "ip_address": d["ip_address"],
            "is_online": bool(d["is_online"]),
            "last_seen": str(d["last_seen"]) if d["last_seen"] else None,
            "establishments_managed": d["establishments_managed"],
        })
    return jsonify(result)


# ── QR Scanner Config ────────────────────────────────────────────────────
@api_bp.route("/scanner/config", methods=["GET"])
def get_scanner_config():
    from app import mysql

    cur = mysql.connection.cursor()
    cur.execute("SELECT `key`, `value` FROM app_settings WHERE `key` IN ('scanner_establishment_id', 'scanner_gate_mode')")
    rows = cur.fetchall()
    cur.close()
    cfg = {row["key"]: row["value"] for row in rows}

    return jsonify({
        "establishment_id": int(cfg.get("scanner_establishment_id", "1")),
        "gate_mode": cfg.get("scanner_gate_mode", "entrance"),
    })


# ── Hardware Command Endpoint (server → ESP32 polling) ──────────────────
@api_bp.route("/hardware/commands/<int:device_id>", methods=["GET"])
def get_hardware_commands(device_id):
    """
    ESP32 polls for gate/slot servo commands.
    ``device_id`` is ``devices.id`` (1–4: one board per establishment in the default seed).
    Returns slot servo actions per establishment plus any queued entrance gate opens.
    """
    device = Device.get_by_id(device_id)
    if not device:
        return jsonify({"error": "Unknown device"}), 404

    Device.heartbeat(device_id)

    est_ids = [int(x.strip()) for x in device["establishments_managed"].split(",") if x.strip()]
    all_commands = {}

    all_gate_commands = {}
    for est_id in est_ids:
        slots = ParkingSlot.get_by_establishment(est_id)
        est_row = Establishment.get_by_id(est_id)
        is_street = est_row and est_row.get("type") == "street"
        commands = []
        for slot in slots:
            if slot["status"] == "reserved":
                # Street: full open on reserved (driver scanned entrance QR); buildings: ready angle only
                action = "open" if is_street else "ready"
            elif slot["status"] == "occupied":
                action = "open"
            else:
                action = "close"
            commands.append({
                "slot_number": slot["slot_number"],
                "servo_action": action,
                "servo_id": slot["servo_id"],
            })
        all_commands[str(est_id)] = commands
        gate_cmds = pop_gate_commands(est_id)
        if gate_cmds:
            all_gate_commands[str(est_id)] = gate_cmds

    return jsonify({
        "device_id": device_id,
        "establishments": all_commands,
        "gate_commands": all_gate_commands,
    })

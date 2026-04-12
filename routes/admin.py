from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from functools import wraps
from models import (
    Establishment, ParkingSlot, Reservation, User,
    GateEvent, SystemLog, Device,
)

admin_bp = Blueprint("admin", __name__)


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != "admin":
            flash("Admin access required.", "danger")
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


@admin_bp.route("/dashboard")
@login_required
@admin_required
def dashboard():
    from app import mysql

    establishments = Establishment.get_with_slot_counts()
    devices = Device.get_with_establishments()
    for e in establishments:
        e["controller"] = Device.get_for_establishment_id(e["id"], devices)
    active_reservations = Reservation.get_active()
    all_slots = ParkingSlot.get_all_with_establishment()
    cur = mysql.connection.cursor()
    cur.execute("SELECT `key`, `value` FROM app_settings WHERE `key` IN ('scanner_establishment_id', 'scanner_gate_mode')")
    rows = cur.fetchall()
    cur.close()
    scanner_config = {row["key"]: row["value"] for row in rows}
    return render_template(
        "admin/dashboard.html",
        establishments=establishments,
        active_reservations=active_reservations,
        all_slots=all_slots,
        devices=devices,
        scanner_establishment_id=int(scanner_config.get("scanner_establishment_id", "1")),
        scanner_gate_mode=scanner_config.get("scanner_gate_mode", "entrance"),
    )


@admin_bp.route("/establishments")
@login_required
@admin_required
def establishments():
    establishments = Establishment.get_with_slot_counts()
    devices = Device.get_with_establishments()
    for e in establishments:
        e["controller"] = Device.get_for_establishment_id(e["id"], devices)
    return render_template("admin/establishments.html", establishments=establishments)


@admin_bp.route("/establishment/<int:est_id>")
@login_required
@admin_required
def establishment_detail(est_id):
    establishment = Establishment.get_by_id(est_id)
    if not establishment:
        flash("Establishment not found.", "danger")
        return redirect(url_for("admin.establishments"))
    slots = ParkingSlot.get_by_establishment(est_id)
    _devices = Device.get_with_establishments()
    linked_device = Device.get_for_establishment_id(est_id, _devices)
    return render_template(
        "admin/establishment_detail.html",
        establishment=establishment,
        slots=slots,
        linked_device=linked_device,
    )


@admin_bp.route("/establishment/<int:est_id>/edit", methods=["POST"])
@login_required
@admin_required
def edit_establishment(est_id):
    establishment = Establishment.get_by_id(est_id)
    if not establishment:
        flash("Establishment not found.", "danger")
        return redirect(url_for("admin.establishments"))

    name = request.form.get("name", "").strip()
    location = request.form.get("location", "").strip()
    est_type = request.form.get("type", "").strip()
    esp_device_id = request.form.get("esp_device_id", "").strip()

    if not name or not location:
        flash("Name and location are required.", "danger")
        return redirect(url_for("admin.establishment_detail", est_id=est_id))

    if est_type not in ("building", "street"):
        flash("Invalid establishment type.", "danger")
        return redirect(url_for("admin.establishment_detail", est_id=est_id))

    Establishment.update(est_id, name=name, location=location, est_type=est_type, esp_device_id=esp_device_id or None)
    flash("Establishment updated successfully.", "success")
    return redirect(url_for("admin.establishment_detail", est_id=est_id))


@admin_bp.route("/reservations")
@login_required
@admin_required
def reservations():
    all_reservations = Reservation.get_all()
    establishments = Establishment.get_with_slot_counts()
    all_slots = ParkingSlot.get_all_with_establishment()
    available_slots = [s for s in all_slots if s["status"] == "available"]

    slots_by_est = {}
    for slot in all_slots:
        est_id = slot["establishment_id"]
        slots_by_est.setdefault(est_id, []).append(slot)

    establishment_cards = []
    for est in establishments:
        est_slots = sorted(slots_by_est.get(est["id"], []), key=lambda x: x["slot_number"])
        establishment_cards.append(
            {
                "id": est["id"],
                "name": est["name"],
                "location": est["location"],
                "type": est["type"],
                "available_count": int(est.get("available_count") or 0),
                "reserved_count": int(est.get("reserved_count") or 0),
                "occupied_count": int(est.get("occupied_count") or 0),
                "slots": est_slots,
            }
        )

    return render_template(
        "admin/reservations.html",
        reservations=all_reservations,
        establishments=establishments,
        establishment_cards=establishment_cards,
        available_slots=available_slots,
    )


@admin_bp.route("/walkin/sell", methods=["POST"])
@login_required
@admin_required
def sell_walkin_slot():
    slot_id = request.form.get("slot_id")
    paid_amount = request.form.get("paid_amount", "50").strip()

    if not slot_id:
        flash("Please select a slot.", "danger")
        return redirect(url_for("admin.reservations"))

    try:
        slot_id = int(slot_id)
        paid_amount = float(paid_amount)
    except (ValueError, TypeError):
        flash("Invalid slot or amount.", "danger")
        return redirect(url_for("admin.reservations"))

    if paid_amount < 0:
        flash("Paid amount cannot be negative.", "danger")
        return redirect(url_for("admin.reservations"))

    slot = ParkingSlot.get_by_id(slot_id)
    if not slot:
        flash("Selected slot not found.", "danger")
        return redirect(url_for("admin.reservations"))
    if slot["status"] != "available":
        flash("Selected slot is no longer available.", "warning")
        return redirect(url_for("admin.reservations"))

    res_id, res_code, qr_file = Reservation.create_walkin(
        current_user.id,
        slot_id,
        slot["establishment_id"],
        paid_amount,
    )
    SystemLog.add(
        "info",
        "admin_walkin",
        f"Walk-in sale created by {current_user.username}: {res_code} at slot {slot_id}, paid ₱{paid_amount:.2f}",
    )
    flash(f"Walk-in transaction created successfully. Ref: {res_code}", "success")
    return redirect(url_for("admin.reservations"))


@admin_bp.route("/reservation/<int:res_id>/cancel", methods=["POST"])
@login_required
@admin_required
def cancel_reservation(res_id):
    Reservation.cancel(res_id)
    flash("Reservation cancelled and refund issued.", "success")
    return redirect(url_for("admin.reservations"))


@admin_bp.route("/reservation/<int:res_id>/complete", methods=["POST"])
@login_required
@admin_required
def complete_reservation(res_id):
    Reservation.complete(res_id)
    flash("Reservation marked as completed.", "success")
    return redirect(url_for("admin.reservations"))


@admin_bp.route("/users")
@login_required
@admin_required
def users():
    drivers = User.get_all_drivers()
    return render_template("admin/users.html", drivers=drivers)


@admin_bp.route("/user/<int:user_id>/toggle", methods=["POST"])
@login_required
@admin_required
def toggle_user(user_id):
    from app import mysql

    cur = mysql.connection.cursor()
    cur.execute("SELECT is_active FROM users WHERE id = %s", (user_id,))
    user = cur.fetchone()
    if user:
        new_status = not user["is_active"]
        cur.execute(
            "UPDATE users SET is_active = %s WHERE id = %s", (new_status, user_id)
        )
        mysql.connection.commit()
        status_text = "activated" if new_status else "deactivated"
        flash(f"User {status_text} successfully.", "success")
    cur.close()
    return redirect(url_for("admin.users"))


@admin_bp.route("/logs")
@login_required
@admin_required
def logs():
    system_logs = SystemLog.get_recent(200)
    gate_events = GateEvent.get_recent(200)
    return render_template("admin/logs.html", system_logs=system_logs, gate_events=gate_events)


@admin_bp.route("/settings")
@login_required
@admin_required
def settings():
    from app import mysql

    cur = mysql.connection.cursor()
    Device.seed_four_controllers_cursor(cur)
    mysql.connection.commit()
    cur.close()

    devices = sorted(
        Device.get_with_establishments(),
        key=lambda d: int(d["id"]),
    )
    cur = mysql.connection.cursor()
    cur.execute("SELECT `key`, `value` FROM app_settings WHERE `key` IN ('scanner_establishment_id', 'scanner_gate_mode')")
    rows = cur.fetchall()
    cur.close()
    scanner_config = {row["key"]: row["value"] for row in rows}
    return render_template(
        "admin/settings.html",
        devices=devices,
        scanner_establishment_id=int(scanner_config.get("scanner_establishment_id", "1")),
        scanner_gate_mode=scanner_config.get("scanner_gate_mode", "entrance"),
    )


@admin_bp.route("/settings/scanner/update", methods=["POST"])
@login_required
@admin_required
def update_scanner_settings():
    from app import mysql

    establishment_id = request.form.get("scanner_establishment_id", "1").strip()
    gate_mode = request.form.get("scanner_gate_mode", "entrance").strip().lower()

    try:
        establishment_id_int = int(establishment_id)
    except (TypeError, ValueError):
        flash("Invalid scanner establishment ID.", "danger")
        return redirect(request.referrer or url_for("admin.settings"))

    if gate_mode not in ("entrance", "exit"):
        flash("Scanner gate mode must be entrance or exit.", "danger")
        return redirect(request.referrer or url_for("admin.settings"))

    cur = mysql.connection.cursor()
    cur.execute("SELECT id FROM establishments WHERE id = %s", (establishment_id_int,))
    est = cur.fetchone()
    if not est:
        cur.close()
        flash("Selected establishment does not exist.", "danger")
        return redirect(request.referrer or url_for("admin.settings"))

    cur.execute(
        "INSERT INTO app_settings (`key`, `value`) VALUES ('scanner_establishment_id', %s) "
        "ON DUPLICATE KEY UPDATE `value` = VALUES(`value`)",
        (str(establishment_id_int),),
    )
    cur.execute(
        "INSERT INTO app_settings (`key`, `value`) VALUES ('scanner_gate_mode', %s) "
        "ON DUPLICATE KEY UPDATE `value` = VALUES(`value`)",
        (gate_mode,),
    )
    mysql.connection.commit()
    cur.close()

    flash("QR scanner settings updated successfully.", "success")
    return redirect(request.referrer or url_for("admin.settings"))


@admin_bp.route("/settings/device/<int:device_id>/update-ip", methods=["POST"])
@login_required
@admin_required
def update_device_ip(device_id):
    ip_address = request.form.get("ip_address", "").strip()
    if not ip_address:
        flash("IP address is required.", "danger")
        return redirect(url_for("admin.settings"))

    Device.update_ip(device_id, ip_address)
    flash(f"IP address updated to {ip_address}.", "success")
    return redirect(url_for("admin.settings"))


@admin_bp.route("/settings/device/<int:device_id>/ping", methods=["POST"])
@login_required
@admin_required
def ping_device(device_id):
    device = Device.get_by_id(device_id)
    if not device or not device["ip_address"]:
        flash("Device IP not configured.", "danger")
        return redirect(url_for("admin.settings"))

    is_online = Device.ping(device["ip_address"])
    Device.update_online_status(device_id, is_online)

    if is_online:
        flash(f"{device['name']} is ONLINE at {device['ip_address']}.", "success")
    else:
        flash(f"{device['name']} is OFFLINE — cannot reach {device['ip_address']}.", "danger")
    return redirect(url_for("admin.settings"))

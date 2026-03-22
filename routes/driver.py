from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from functools import wraps
from models import (
    Establishment, ParkingSlot, Reservation,
    WalletTransaction, User,
)
from config import Config

driver_bp = Blueprint("driver", __name__)


def driver_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != "driver":
            flash("Driver access required.", "danger")
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


@driver_bp.route("/dashboard")
@login_required
@driver_required
def dashboard():
    establishments = Establishment.get_with_slot_counts()
    my_reservations = Reservation.get_by_user(current_user.id)
    active_count = sum(1 for r in my_reservations if r["status"] == "active")
    user = User.get_by_id(current_user.id)
    return render_template(
        "driver/dashboard.html",
        establishments=establishments,
        reservations=my_reservations,
        active_count=active_count,
        wallet_balance=user.wallet_balance,
    )


@driver_bp.route("/parking/<int:est_id>")
@login_required
@driver_required
def view_parking(est_id):
    establishment = Establishment.get_by_id(est_id)
    if not establishment:
        flash("Establishment not found.", "danger")
        return redirect(url_for("driver.dashboard"))
    slots = ParkingSlot.get_by_establishment(est_id)
    return render_template(
        "driver/parking.html",
        establishment=establishment,
        slots=slots,
        reservation_cost=Config.RESERVATION_COST,
    )


@driver_bp.route("/reserve/<int:slot_id>", methods=["POST"])
@login_required
@driver_required
def reserve_slot(slot_id):
    slot = ParkingSlot.get_by_id(slot_id)
    if not slot:
        flash("Slot not found.", "danger")
        return redirect(url_for("driver.dashboard"))

    if slot["status"] != "available":
        flash("This slot is no longer available.", "warning")
        return redirect(url_for("driver.view_parking", est_id=slot["establishment_id"]))

    user = User.get_by_id(current_user.id)
    cost = Config.RESERVATION_COST

    if user.wallet_balance < cost:
        flash(f"Insufficient balance. You need ₱{cost:.2f} but have ₱{user.wallet_balance:.2f}.", "danger")
        return redirect(url_for("driver.wallet"))

    active_reservations = Reservation.get_by_user(current_user.id)
    active_count = sum(1 for r in active_reservations if r["status"] == "active")
    if active_count >= 2:
        flash("You can only have 2 active reservations at a time.", "warning")
        return redirect(url_for("driver.view_parking", est_id=slot["establishment_id"]))

    res_id, res_code, qr_file = Reservation.create(
        current_user.id, slot_id, slot["establishment_id"], cost
    )

    flash(f"Reservation successful! Code: {res_code}", "success")
    return redirect(url_for("driver.reservation_detail", res_id=res_id))


@driver_bp.route("/reservation/<int:res_id>")
@login_required
@driver_required
def reservation_detail(res_id):
    from app import mysql

    cur = mysql.connection.cursor()
    cur.execute(
        """SELECT r.*, e.name as establishment_name, ps.slot_number
           FROM reservations r
           JOIN establishments e ON r.establishment_id = e.id
           JOIN parking_slots ps ON r.slot_id = ps.id
           WHERE r.id = %s AND r.user_id = %s""",
        (res_id, current_user.id),
    )
    reservation = cur.fetchone()
    cur.close()

    if not reservation:
        flash("Reservation not found.", "danger")
        return redirect(url_for("driver.dashboard"))

    return render_template("driver/reservation_detail.html", reservation=reservation)


@driver_bp.route("/reservation/<int:res_id>/cancel", methods=["POST"])
@login_required
@driver_required
def cancel_reservation(res_id):
    from app import mysql

    cur = mysql.connection.cursor()
    cur.execute(
        "SELECT * FROM reservations WHERE id = %s AND user_id = %s",
        (res_id, current_user.id),
    )
    reservation = cur.fetchone()
    cur.close()

    if not reservation:
        flash("Reservation not found.", "danger")
        return redirect(url_for("driver.dashboard"))

    if reservation["status"] != "active":
        flash("Only active reservations can be cancelled.", "warning")
        return redirect(url_for("driver.dashboard"))

    Reservation.cancel(res_id)
    flash("Reservation cancelled. Refund has been credited to your wallet.", "success")
    return redirect(url_for("driver.dashboard"))


@driver_bp.route("/reservations")
@login_required
@driver_required
def my_reservations():
    reservations = Reservation.get_by_user(current_user.id)
    return render_template("driver/reservations.html", reservations=reservations)


@driver_bp.route("/wallet")
@login_required
@driver_required
def wallet():
    user = User.get_by_id(current_user.id)
    transactions = WalletTransaction.get_by_user(current_user.id)
    return render_template(
        "driver/wallet.html",
        balance=user.wallet_balance,
        transactions=transactions,
    )


@driver_bp.route("/wallet/topup", methods=["POST"])
@login_required
@driver_required
def topup():
    try:
        amount = float(request.form.get("amount", 0))
    except (ValueError, TypeError):
        flash("Invalid amount.", "danger")
        return redirect(url_for("driver.wallet"))

    if amount < 50:
        flash("Minimum top-up is ₱50.00.", "warning")
        return redirect(url_for("driver.wallet"))

    if amount > 10000:
        flash("Maximum top-up is ₱10,000.00.", "warning")
        return redirect(url_for("driver.wallet"))

    WalletTransaction.topup(current_user.id, amount)
    flash(f"₱{amount:.2f} added to your wallet.", "success")
    return redirect(url_for("driver.wallet"))


@driver_bp.route("/profile")
@login_required
@driver_required
def profile():
    user = User.get_by_id(current_user.id)
    return render_template("driver/profile.html", user=user)


@driver_bp.route("/profile/edit", methods=["POST"])
@login_required
@driver_required
def edit_profile():
    from werkzeug.security import check_password_hash

    email = request.form.get("email", "").strip()
    plate_number = request.form.get("plate_number", "").strip()
    phone = request.form.get("phone", "").strip()
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not email:
        flash("Email is required.", "danger")
        return redirect(url_for("driver.profile"))

    user = User.get_by_id(current_user.id)

    existing = User.get_by_email(email)
    if existing and existing.id != current_user.id:
        flash("Email is already taken by another account.", "danger")
        return redirect(url_for("driver.profile"))

    if new_password:
        if not current_password:
            flash("Current password is required to set a new password.", "danger")
            return redirect(url_for("driver.profile"))
        if not user.check_password(current_password):
            flash("Current password is incorrect.", "danger")
            return redirect(url_for("driver.profile"))
        if len(new_password) < 6:
            flash("New password must be at least 6 characters.", "danger")
            return redirect(url_for("driver.profile"))
        if new_password != confirm_password:
            flash("New passwords do not match.", "danger")
            return redirect(url_for("driver.profile"))

    User.update_profile(
        current_user.id,
        email=email,
        plate_number=plate_number or None,
        phone=phone or None,
        new_password=new_password or None,
    )

    flash("Profile updated successfully.", "success")
    return redirect(url_for("driver.profile"))

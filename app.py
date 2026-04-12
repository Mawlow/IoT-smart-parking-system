import os
from flask import Flask, redirect, url_for
from flask_login import LoginManager
from flask_socketio import SocketIO
from flask_mysqldb import MySQL
from config import Config

mysql = MySQL()
socketio = SocketIO()
login_manager = LoginManager()


def ensure_db_columns(app):
    """Lightweight runtime migration for required reservation billing columns."""
    required_columns = {
        "parking_hours": "INT DEFAULT NULL",
        "total_fee": "DECIMAL(10, 2) NOT NULL DEFAULT 50.00",
        "extra_fee": "DECIMAL(10, 2) NOT NULL DEFAULT 0.00",
    }

    try:
        with app.app_context():
            cur = mysql.connection.cursor()
            cur.execute(
                """
                SELECT COLUMN_NAME
                FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'reservations'
                """,
                (app.config["MYSQL_DB"],),
            )
            existing_columns = {row["COLUMN_NAME"] for row in cur.fetchall()}

            for col_name, col_def in required_columns.items():
                if col_name not in existing_columns:
                    cur.execute(f"ALTER TABLE reservations ADD COLUMN {col_name} {col_def}")

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS app_settings (
                    `key` VARCHAR(100) PRIMARY KEY,
                    `value` VARCHAR(255) NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                )
                """
            )
            cur.execute(
                "INSERT IGNORE INTO app_settings (`key`, `value`) VALUES "
                "('scanner_establishment_id', '1'), ('scanner_gate_mode', 'entrance')"
            )

            # One-time cleanup: duplicate establishment names (keep lowest id) — same as setup_db seed fix
            cur.execute(
                """
                DELETE e1 FROM establishments e1
                INNER JOIN establishments e2 ON e1.name = e2.name AND e1.id > e2.id
                """
            )

            from models import Device

            Device.seed_four_controllers_cursor(cur)

            mysql.connection.commit()
            cur.close()
    except Exception:
        # Keep app startup resilient if DB is unreachable; regular routes will surface errors.
        pass


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    mysql.init_app(app)
    socketio.init_app(app, cors_allowed_origins="*")
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "info"
    ensure_db_columns(app)

    os.makedirs(app.config["QR_CODE_FOLDER"], exist_ok=True)

    from models import User

    @login_manager.user_loader
    def load_user(user_id):
        return User.get_by_id(int(user_id))

    from routes.auth import auth_bp
    from routes.admin import admin_bp
    from routes.driver import driver_bp
    from routes.api import api_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(driver_bp, url_prefix="/driver")
    app.register_blueprint(api_bp, url_prefix="/api")

    @app.route("/")
    def index():
        return redirect(url_for("auth.login"))

    return app


if __name__ == "__main__":
    app = create_app()
    socketio.init_app(app, cors_allowed_origins="*", async_mode="threading")
    app.run(debug=True, host="0.0.0.0", port=5000)

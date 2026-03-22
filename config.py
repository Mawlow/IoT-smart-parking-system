import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "smart-parking-secret-key-2026")

    MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
    MYSQL_DB = os.environ.get("MYSQL_DB", "smart_parking")
    MYSQL_CURSORCLASS = "DictCursor"

    RESERVATION_COST = 50.00
    HOURLY_RATE = 50.00
    INCLUDED_HOURS = 1
    DEFAULT_WALLET_BALANCE = 200.00
    QR_CODE_FOLDER = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "static", "qrcodes"
    )

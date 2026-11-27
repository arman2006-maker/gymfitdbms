import os
from urllib.parse import urlparse


def _get_db_config():
    """Build MySQL configuration from Railway/env variables with local fallback."""
    mysql_url = os.environ.get("MYSQL_URL") or os.environ.get("DATABASE_URL")
    if mysql_url:
        parsed = urlparse(mysql_url)
        return {
            "host": parsed.hostname or "localhost",
            "port": parsed.port or 3306,
            "user": parsed.username or "gym_app",
            "password": parsed.password or "",
            "database": parsed.path.lstrip("/") or "railway",
        }

    return {
        "host": os.environ.get("MYSQLHOST") or os.environ.get("DB_HOST", "localhost"),
        "port": int(os.environ.get("MYSQLPORT") or os.environ.get("DB_PORT", 3306)),
        "user": os.environ.get("MYSQLUSER") or os.environ.get("DB_USER", "gym_app"),
        "password": os.environ.get("MYSQLPASSWORD") or os.environ.get("DB_PASSWORD", "GymApp@2026"),
        "database": os.environ.get("MYSQLDATABASE") or os.environ.get("DB_NAME", "gym_management"),
    }


DB_CONFIG = _get_db_config()
SECRET_KEY = os.environ.get("SECRET_KEY", "gym-management-secret-key")

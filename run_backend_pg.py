"""Start the local backend using .env or a hidden password prompt."""
import getpass
import logging
import os
import traceback

from backend.config import PROJECT_ROOT, database_options
from backend.database.postgres_connection import get_pg_connection
from backend.security import security_settings
import psycopg
import uvicorn


def database_error_details(error):
    """Keep the driver diagnostic useful while removing the entered password."""
    detail = str(error)
    password = os.getenv("UAV_PG_PASSWORD")
    if password:
        detail = detail.replace(password, "[hidden]")
        escaped = repr(password)[1:-1]
        if escaped != password:
            detail = detail.replace(escaped, "[hidden]")
    code = getattr(error, "sqlstate", None) or "unavailable"
    return f"Chi tiet ({type(error).__name__}, SQLSTATE={code}): {detail[:2000]}"


def database_startup_error(error):
    """Give an actionable diagnostic without printing connection secrets."""
    state = getattr(error, "sqlstate", None)
    message = str(error).lower()
    if state in {"42P01", "42703"}:
        return (
            "Database thieu bang/cot can thiet. Chay:\n"
            ".\\.venv\\Scripts\\python.exe -m backend.database.init_pg\n"
            "Sau do chay lai run_backend_pg.py."
        )
    if state == "28P01" or "password authentication failed" in message:
        return (
            "Dang nhap PostgreSQL that bai. Kiem tra mat khau cua tai khoan "
            + os.getenv("UAV_PG_USER", "uav_backend")
            + " (khong phai mat khau tai khoan postgres neu hai tai khoan khac nhau)."
        )
    if state == "3D000" or ("database" in message and "does not exist" in message):
        return "Database chua ton tai. Kiem tra UAV_PG_DATABASE va buoc tao database trong README.md."
    if state == "42501":
        return "Tai khoan PostgreSQL chua du quyen truy cap bang. Kiem tra owner/quyen cua database."
    if isinstance(error, psycopg.OperationalError):
        return (
            "Khong ket noi duoc PostgreSQL. Kiem tra dich vu, host, port, database va tai khoan "
            "trong .env; neu vua nhap mat khau, kiem tra lai mat khau."
        )
    return "Kiem tra database that bai (" + type(error).__name__ + "). Kiem tra cau hinh trong README.md."


def main():
    settings = security_settings()
    host, port = os.getenv("UAV_HOST", "127.0.0.1"), int(os.getenv("UAV_PORT", "8003"))
    if settings.environment == "production" and host != "127.0.0.1":
        raise SystemExit("Production backend must bind UAV_HOST=127.0.0.1 behind Caddy.")
    if not os.getenv("UAV_PG_PASSWORD"):
        if settings.environment == "production":
            raise SystemExit("Production requires UAV_PG_PASSWORD in the private .env or service environment.")
        password = getpass.getpass("Mat khau PostgreSQL uav_backend: ")
        if not password or "\x00" in password:
            raise SystemExit("Mat khau rong hoac chua ky tu khong hop le. Chay lai va nhap mat khau truc tiep.")
        os.environ["UAV_PG_PASSWORD"] = password
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # Fail early with an actionable message rather than opening a broken demo.
    stage = "ket noi PostgreSQL"
    try:
        with get_pg_connection() as conn:
            stage = "kiem tra bang sessions"
            conn.execute("SELECT session_id, last_error FROM sessions LIMIT 0")
            stage = "kiem tra bang detections"
            conn.execute("SELECT detection_id, snapshot_path FROM detections LIMIT 0")
            stage = "kiem tra tai khoan Web va phien dang nhap"
            conn.execute("SELECT token_hash, expires_at, last_seen, revoked_at FROM auth_sessions LIMIT 0")
            conn.execute("SELECT attempt_key, attempts FROM auth_login_attempts LIMIT 0")
            admins = conn.execute("SELECT COUNT(*) AS n FROM app_users WHERE is_active AND role = 'admin'").fetchone()["n"]
    except Exception as error:
        settings = database_options()
        endpoint = ", ".join(
            f"{key}={settings[key]}" for key in ("host", "port", "dbname", "user")
        )
        diagnostic = (
            database_startup_error(error) + "\n"
            + "Buoc that bai: " + stage + "\n"
            + "Ket noi: " + endpoint + "\n"
            + database_error_details(error)
        )
        try:
            report = PROJECT_ROOT / "runtime" / "last_startup_error.txt"
            report.parent.mkdir(parents=True, exist_ok=True)
            trace = traceback.format_exc()
            password = os.getenv("UAV_PG_PASSWORD")
            if password:
                trace = trace.replace(password, "[hidden]")
                escaped = repr(password)[1:-1]
                if escaped != password:
                    trace = trace.replace(escaped, "[hidden]")
            report.write_text(diagnostic + "\n\n" + trace, encoding="utf-8")
        except OSError:
            pass
        raise SystemExit(diagnostic) from None
    if not (PROJECT_ROOT / "models/trained/gks_field_ft_10e/weights/best.pt").is_file():
        raise SystemExit("Khong tim thay model AI. Kiem tra thu muc models/trained.")
    if not admins:
        raise SystemExit("Chua co quan tri vien Web. Chay: .\\.venv\\Scripts\\python.exe manage_users.py create-admin --username admin")
    print(f"Web: {settings.public_origin}/login")
    if settings.api_docs:
        print(f"API: {settings.public_origin}/docs (can dang nhap)")
    # Forwarded headers are interpreted only by the application using its explicit origin.
    uvicorn.run("backend.main_pg:app", host=host, port=port, reload=False, workers=1,
                proxy_headers=False, access_log=False, limit_concurrency=100,
                timeout_keep_alive=15, timeout_graceful_shutdown=10)


if __name__ == "__main__":
    main()

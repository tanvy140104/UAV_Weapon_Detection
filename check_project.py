"""Check local dependencies, demo assets, and optional real AI/PostgreSQL readiness."""
import argparse
from datetime import datetime, timezone
import getpass
from importlib import metadata
import json
import os
from pathlib import Path
import re
import sys

from backend.config import PROJECT_ROOT


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ai", action="store_true", help="Load the real model and infer one video frame")
    parser.add_argument("--database", action="store_true", help="Check the configured database/schema (read only)")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "runtime/verification/latest.json")
    args = parser.parse_args(argv)
    checks = []

    def record(name, ok, detail):
        checks.append({"name": name, "status": "PASS" if ok else "FAIL", "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)

    record("Python", sys.version_info[:2] == (3, 12), sys.version.split()[0] + " (expected 3.12)")
    for line in (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        match = re.match(r"([A-Za-z0-9_-]+)(?:\[.*?\])?==([^\s#]+)", line)
        if not match:
            continue
        name, expected = match.groups()
        try:
            actual = metadata.version(name)
            # A pinned public release also accepts its CPU/CUDA local builds.
            matches = actual == expected or ("+" not in expected and actual.partition("+")[0] == expected)
            record(name, matches, actual + " (expected " + expected + ")")
        except metadata.PackageNotFoundError:
            record(name, False, "not installed; install requirements.txt")

    required = ["frontend/index.html", "frontend/script.js", "frontend/history.js", "frontend/style.css",
                "frontend/login.html", "frontend/login.js", "frontend/auth.js",
                "backend/database/schema.sql", "models/trained/gks_field_ft_10e/weights/best.pt"]
    for relative in required:
        record(relative, (PROJECT_ROOT / relative).is_file(), "present" if (PROJECT_ROOT / relative).is_file() else "missing")

    frame = None
    try:
        import cv2
        capture = cv2.VideoCapture(str(PROJECT_ROOT / "data/videos/test.mp4"))
        try:
            ok, frame = capture.read()
            if not capture.isOpened() or not ok or frame is None:
                raise ValueError("cannot open/decode data/videos/test.mp4")
            record("Demo video", True, f"{frame.shape[1]}x{frame.shape[0]}; first frame decoded")
        finally:
            capture.release()
    except Exception as error:
        record("Demo video", False, type(error).__name__)

    if args.database:
        if not os.getenv("UAV_PG_PASSWORD") and sys.stdin.isatty():
            os.environ["UAV_PG_PASSWORD"] = getpass.getpass("Mat khau PostgreSQL: ")
        try:
            from backend.database.postgres_connection import get_pg_connection
            with get_pg_connection() as connection:
                connection.execute("SET TRANSACTION READ ONLY")
                connection.execute("SELECT session_id, source_type, source, status, created_at, last_error FROM sessions LIMIT 0")
                connection.execute("SELECT detection_id, session_id, label, confidence, x1, y1, x2, y2, detected_at, alert_status, snapshot_path FROM detections LIMIT 0")
                connection.execute("SELECT user_id, username, role, is_active FROM app_users LIMIT 0")
                connection.execute("SELECT token_hash, expires_at, last_seen, revoked_at FROM auth_sessions LIMIT 0")
                connection.execute("SELECT attempt_key, attempts FROM auth_login_attempts LIMIT 0")
            record("PostgreSQL/schema", True, "read-only queries passed")
        except Exception as error:
            # Driver messages can contain connection values; keep diagnostics secret-free.
            record("PostgreSQL/schema", False, type(error).__name__ + "; check .env and run backend.database.init_pg")

    try:
        from backend.security import security_settings
        security = security_settings()
        record("Security configuration", True, security.environment + "; authentication required; origin=" + security.public_origin)
    except (ValueError, TypeError):
        record("Security configuration", False, "Check UAV_ENV, UAV_PUBLIC_ORIGIN, allowed hosts and secure cookies")

    if args.ai:
        if frame is None:
            record("Real YOLO inference", False, "no readable demo frame")
        else:
            try:
                from backend.services.detection_service import CLASS_NAMES, detect_frame, get_model
                actual_names = {int(key): str(value).lower() for key, value in get_model().names.items()}
                if actual_names != CLASS_NAMES:
                    raise ValueError("Model class names do not match the application")
                detections = detect_frame(frame)
                record("Real YOLO inference", True, f"{len(detections)} detections; model loaded, forward pass completed")
            except Exception as error:
                record("Real YOLO inference", False, type(error).__name__)

    result = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "success": all(check["status"] == "PASS" for check in checks),
        "real_ai_checked": args.ai, "database_checked": args.database,
        "checks": checks,
        "scope": "Operational checks; does not measure model accuracy or verify physical UAV/webcam hardware.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Check report: {args.output}", flush=True)
    return 0 if result["success"] else 1


if __name__ == "__main__":
    sys.exit(main())

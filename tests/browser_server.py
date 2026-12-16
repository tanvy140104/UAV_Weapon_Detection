"""Test-only HTTP server with deterministic AI; never used by the demo launcher."""
import os
from pathlib import Path

if os.getenv("UAV_TEST_ISOLATED") != "1" or os.getenv("UAV_PG_DATABASE") != "uav_backend_test":
    raise SystemExit("This server requires the isolated backend test runner.")

from backend.main_pg import app
import backend.services.video_service_pg as video_module
import backend.detection_api as detection_module
from backend.services.evidence_service import evidence_service
from tests.auth_helpers import ensure_user
ensure_user("browser-test-operator", "operator")

# The database and JPEGs must both stay inside the isolated test run.
run_dir = Path(os.environ["UAV_TEST_RUN_DIR"]).resolve()
allowed = (Path(__file__).resolve().parents[1] / "runtime/test-runs").resolve()
if not run_dir.is_relative_to(allowed):
    raise SystemExit("Test artifacts must be inside runtime/test-runs.")
evidence_service.project_root = run_dir / "browser-artifacts"
evidence_service.evidence_dir = evidence_service.project_root / "data/evidence"

def fixture_detection(frame):
    return [{"label": "knife", "confidence": 0.9,
             "bbox": {"x1": 40, "y1": 50, "x2": 160, "y2": 180}}]

video_module.detect_frame = fixture_detection
detection_module.detect_frame = fixture_detection

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["UAV_TEST_HTTP_PORT"]), log_level="warning")

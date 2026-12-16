"""Build a runnable submission ZIP without private data, datasets, or virtualenvs."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "runtime/submission/UAV_Weapon_Detection.zip")
    args = parser.parse_args()
    files = []
    for folder in ("backend", "frontend", "tests", "docs", "project_archive/ai_training",
                   "project_archive/ai_evaluation", "project_archive/utilities", "project_archive/database_setup"):
        files.extend(p for p in (ROOT / folder).rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts
                     and not p.name.startswith("~$") and p.suffix not in (".pyc", ".pyo", ".tmp"))
    files.extend(ROOT / name for name in (
        "README.md", "HANDOVER.md", "DEMO_BACKEND.md", "requirements.txt", "requirements-dev.txt",
        ".env.example", ".gitignore", ".gitattributes", "run_backend_pg.py", "run_backend_tests.py",
        "check_project.py", "build_submission.py", "manage_users.py", "verify_deployment.py", "data/videos/test.mp4",
        "models/trained/gks_field_ft_10e/weights/best.pt",
    ))
    files.extend(path for path in (ROOT / "deploy").iterdir()
                 if path.is_file() and (path.suffix == ".ps1" or path.name in {
                     "Caddyfile", ".env.production.example", "cloudflared.yml.example"}))
    missing = [str(p.relative_to(ROOT)) for p in files if not p.is_file()]
    if missing:
        raise SystemExit("Missing required files: " + ", ".join(missing))
    # Include lightweight AI evidence when available locally; datasets stay outside the ZIP.
    for relative in (
        "models/trained/gks_yolo11n_30e/args.yaml", "models/trained/gks_yolo11n_30e/results.csv",
        "models/trained/gks_field_ft_10e/args.yaml", "models/trained/gks_field_ft_10e/results.csv",
        "models/evaluation/gks_field_ft_10e_test/summary.txt",
        "models/evaluation/holdout_ab_20261123_195848_655067/summary.txt",
        "models/evaluation/holdout_ab_20261123_195848_655067/comparison.csv",
    ):
        path = ROOT / relative
        if path.is_file():
            files.append(path)
    files = sorted(p for p in set(files) if p.resolve() != args.output.resolve())
    manifest = {"created_at": datetime.now().isoformat(), "files": []}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.output, "w", compression=ZIP_DEFLATED) as archive:
        for path in files:
            relative = path.relative_to(ROOT).as_posix()
            data = path.read_bytes()
            archive.writestr("UAV_Weapon_Detection/" + relative, data)
            manifest["files"].append({"path": relative, "sha256": hashlib.sha256(data).hexdigest()})
        archive.writestr("UAV_Weapon_Detection/submission_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    with ZipFile(args.output) as archive:
        if archive.testzip() is not None:
            raise SystemExit("ZIP verification failed")
        names = archive.namelist()
        assert not any("/.venv/" in name or "/.git/" in name or name.endswith("/.env") for name in names)
    print(f"Submission: {args.output}\nFiles: {len(files)}\nBytes: {args.output.stat().st_size}")


if __name__ == "__main__":
    main()

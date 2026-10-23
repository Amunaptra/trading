from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from prefect import flow, task
except ImportError:  # pragma: no cover - flow must stay runnable without Prefect installed
    def flow(*_args, **_kwargs):
        def decorator(fn):
            return fn
        return decorator

    def task(*_args, **_kwargs):
        def decorator(fn):
            return fn
        return decorator


def resolve_root() -> Path:
    remote_root = Path("/srv/ai-server/trading")
    if remote_root.exists():
        return remote_root
    return Path(__file__).resolve().parents[3]


ROOT = resolve_root()
AUDIT_SCRIPT = ROOT / "ui_layer/scripts/system_health_audit.py"
HEALTH_REPORT = ROOT / "ui_layer/runtime/system_health_report.json"
SERVICE_REGISTRY = ROOT / "ui_layer/runtime/service_registry_snapshot.json"
EXPECTED_OUTPUTS = [HEALTH_REPORT, SERVICE_REGISTRY]
MAX_OUTPUT_AGE_SECONDS = 180


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def file_meta(path: Path) -> dict[str, Any]:
    exists = path.exists()
    stat = path.stat() if exists else None
    age_seconds = None
    if stat is not None:
        age_seconds = max(0.0, time.time() - stat.st_mtime)
    return {
        "path": str(path),
        "exists": exists,
        "size_bytes": stat.st_size if stat is not None else None,
        "mtime": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat() if stat is not None else None,
        "age_seconds": round(age_seconds, 2) if age_seconds is not None else None,
    }


def read_json_safe(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


@task(name="system-health-audit-task")
def run_system_health_audit(dry_run: bool = True) -> dict[str, Any]:
    if dry_run:
        return {
            "status": "dry_run",
            "owner": "systemd",
            "command": [str(AUDIT_SCRIPT)],
            "cwd": str(ROOT),
            "timeout_seconds": 45,
            "expected_outputs": [str(path) for path in EXPECTED_OUTPUTS],
            "notes": [
                "Diagnostic snapshot writer only.",
                "Flow is a shadow deployment candidate; live owner remains systemd.",
            ],
        }

    started = time.time()
    proc = subprocess.run(
        [str(AUDIT_SCRIPT)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    outputs = [file_meta(path) for path in EXPECTED_OUTPUTS]
    stale_outputs = [
        item["path"]
        for item in outputs
        if not item.get("exists")
        or item.get("age_seconds") is None
        or float(item["age_seconds"]) > MAX_OUTPUT_AGE_SECONDS
    ]
    health_payload = read_json_safe(HEALTH_REPORT)
    registry_payload = read_json_safe(SERVICE_REGISTRY)
    health_summary = (health_payload.get("summary") or {}) if isinstance(health_payload, dict) else {}
    return {
        "status": "ok" if proc.returncode == 0 and not stale_outputs else "failed",
        "returncode": proc.returncode,
        "duration_seconds": round(time.time() - started, 3),
        "stdout_tail": (proc.stdout or "")[-1200:],
        "stderr_tail": (proc.stderr or "")[-1200:],
        "outputs": outputs,
        "stale_outputs": stale_outputs,
        "health_summary": {
            "overall": health_payload.get("overall"),
            "critical_issues": health_summary.get("critical_issues"),
            "services_ok": health_summary.get("services_ok"),
            "services_total": health_summary.get("services_total"),
            "files_ok": health_summary.get("files_ok"),
            "files_total": health_summary.get("files_total"),
            "endpoints_ok": health_summary.get("endpoints_ok"),
            "endpoints_total": health_summary.get("endpoints_total"),
        },
        "registry_summary": (registry_payload.get("summary") or {}),
        "ran_at": now_iso(),
    }


@flow(name="system-health-audit-shadow")
def system_health_audit_flow(dry_run: bool = True) -> dict[str, Any]:
    return run_system_health_audit(dry_run=dry_run)


def main() -> int:
    parser = argparse.ArgumentParser(description="Dedicated Prefect-style flow for system_health_audit")
    parser.add_argument("--dry-run", action="store_true", help="Render the command and contracts only")
    parser.add_argument("--run", action="store_true", help="Execute the underlying audit script once")
    args = parser.parse_args()

    if args.run:
        result = system_health_audit_flow(dry_run=False)
        print(json.dumps(result, indent=2))
        return 0 if result.get("status") == "ok" else 1

    result = system_health_audit_flow(dry_run=True)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def resolve_root() -> Path:
    remote_root = Path("/srv/ai-server/trading")
    if remote_root.exists():
        return remote_root
    return Path(__file__).resolve().parents[2]


ROOT = resolve_root()
WAVE2_AUDIT_PATH = ROOT / "maintenance/prefect/runtime/wave2_parity_audit.json"
SERVICE_REGISTRY_PATH = ROOT / "ui_layer/runtime/service_registry_snapshot.json"
OUT_PATH = ROOT / "maintenance/prefect/runtime/system_health_audit_prefect_deployment.json"
FLOW_PATH = ROOT / "maintenance/prefect/flows/system_health_audit_flow.py"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def prefect_available() -> bool:
    return importlib.util.find_spec("prefect") is not None


def find_ready_job(audit: dict[str, Any], name: str) -> dict[str, Any]:
    for job in audit.get("jobs") or []:
        if job.get("name") != name:
            continue
        if ((job.get("migration_decision") or {}).get("decision") or "") == "ready_for_prefect_dry_run":
            return job
    return {}


def load_wave2_audit() -> dict[str, Any]:
    audit = read_json(WAVE2_AUDIT_PATH)
    if audit:
        return audit
    snapshot = read_json(SERVICE_REGISTRY_PATH)
    topology = snapshot.get("topology") or {}
    plan = topology.get("migration_plan") or {}
    embedded = plan.get("wave_2_parity") or {}
    if isinstance(embedded, dict):
        return embedded
    return {}


def build_contract() -> dict[str, Any]:
    audit = load_wave2_audit()
    ready_job = find_ready_job(audit, "system_health_audit")
    contract = {
        "schema_version": "prefect_shadow_deployment_contract_v1",
        "built_at": now_iso(),
        "deployment_name": "system-health-audit-shadow",
        "flow_name": "system-health-audit-shadow",
        "entrypoint": str(FLOW_PATH),
        "callable": "system_health_audit_flow",
        "owner": {
            "live_runtime": "systemd",
            "shadow_runtime": "prefect_candidate",
            "cutover_allowed": False,
        },
        "mode": {
            "initial_mode": "manual_shadow",
            "default_parameters": {"dry_run": True},
            "concurrency_limit": 1,
            "schedule_enabled": False,
        },
        "audit_gate": {
            "wave": audit.get("wave"),
            "audit_overall": audit.get("overall"),
            "ready_for_dry_run_count": audit.get("ready_for_dry_run_count"),
            "deferred_count": audit.get("deferred_count"),
            "target_job_ready": bool(ready_job),
            "target_job": ready_job,
        },
        "runner_examples": {
            "dry_run": f"python3 {FLOW_PATH} --dry-run",
            "run_once": f"python3 {FLOW_PATH} --run",
        },
        "prefect_runtime": {
            "available": prefect_available(),
            "example_commands": [
                f"python3 {FLOW_PATH} --dry-run",
                f"python3 {FLOW_PATH} --run",
            ],
            "notes": [
                "This contract is valid even when Prefect is not installed yet.",
                "Only after package install should CLI deployment/apply commands be introduced.",
            ],
        },
        "verification_contract": {
            "expected_outputs": [
                str(ROOT / "ui_layer/runtime/system_health_report.json"),
                str(ROOT / "ui_layer/runtime/service_registry_snapshot.json"),
            ],
            "max_output_age_seconds": 180,
            "required_health_overall": "ok",
        },
        "rollback": {
            "action": "delete this deployment contract and keep systemd-only ownership",
            "safe_because": "no live scheduler cutover is performed by this file",
        },
    }
    return contract


def main() -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    contract = build_contract()
    OUT_PATH.write_text(json.dumps(contract, indent=2), encoding="utf-8")
    print(json.dumps({
        "written": str(OUT_PATH),
        "target_job_ready": contract["audit_gate"]["target_job_ready"],
        "prefect_available": contract["prefect_runtime"]["available"],
        "mode": contract["mode"]["initial_mode"],
    }, indent=2))
    return 0 if contract["audit_gate"]["target_job_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

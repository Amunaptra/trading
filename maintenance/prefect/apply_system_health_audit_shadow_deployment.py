from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def resolve_root() -> Path:
    remote_root = Path("/srv/ai-server/trading")
    if remote_root.exists():
        return remote_root
    return Path(__file__).resolve().parents[2]


ROOT = resolve_root()
OUT_PATH = ROOT / "maintenance/prefect/runtime/system_health_audit_shadow_apply_result.json"
DEPLOYMENT_CONTRACT = ROOT / "maintenance/prefect/runtime/system_health_audit_prefect_deployment.json"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def main() -> int:
    from prefect.deployments.runner import RunnerDeployment
    from prefect.runner.storage import LocalStorage

    deployment = RunnerDeployment.from_storage(
        storage=LocalStorage(str(ROOT)),
        entrypoint="maintenance/prefect/flows/system_health_audit_flow.py:system_health_audit_flow",
        name="manual-shadow",
        flow_name="system-health-audit-shadow",
        paused=True,
        parameters={"dry_run": True},
        tags=["shadow", "warm", "diagnostic", "system-health"],
        description="Manual shadow deployment for system_health_audit. Live owner remains systemd.",
        version="wave2-shadow-v1",
    )
    deployment_id = deployment.apply(
        work_pool_name="system-health-shadow-process",
        job_variables={
            "working_dir": str(ROOT),
            "env": {
                "PYTHONPATH": str(ROOT),
            },
        },
    )

    result = {
        "schema_version": "prefect_shadow_apply_result_v1",
        "applied_at": now_iso(),
        "deployment_id": str(deployment_id),
        "deployment_name": "manual-shadow",
        "flow_name": "system-health-audit-shadow",
        "work_pool_name": "system-health-shadow-process",
        "default_parameters": {"dry_run": True},
        "contract_path": str(DEPLOYMENT_CONTRACT),
        "notes": [
            "Deployment is manual-only; no schedule is created here.",
            "Live owner remains systemd.",
        ],
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

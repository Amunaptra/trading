from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def resolve_root() -> Path:
    remote_root = Path("/srv/ai-server/trading")
    if remote_root.exists():
        return remote_root
    return Path(__file__).resolve().parents[2]


ROOT = resolve_root()
OUT_PATH = ROOT / "maintenance/prefect/runtime/shadow_stack_contract.json"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_contract() -> dict:
    venv_python = ROOT / "maintenance/prefect/.venv/bin/python"
    venv_prefect = ROOT / "maintenance/prefect/.venv/bin/prefect"
    return {
        "schema_version": "prefect_shadow_stack_contract_v1",
        "built_at": now_iso(),
        "api": {
            "url": "http://127.0.0.1:4200/api",
            "host": "127.0.0.1",
            "port": 4200,
            "mode": "local_server",
            "scheduler_enabled": False,
            "services_enabled": False,
        },
        "owner": {
            "live_runtime": "systemd",
            "shadow_runtime": "prefect_local_server",
            "cutover_allowed": False,
        },
        "server_start": {
            "command": f"PREFECT_API_URL=http://127.0.0.1:4200/api {venv_prefect} server start --host 127.0.0.1 --port 4200 --no-services --no-ui --background",
        },
        "work_pool": {
            "name": "system-health-shadow-process",
            "type": "process",
            "create_command": f"PREFECT_API_URL=http://127.0.0.1:4200/api {venv_prefect} work-pool create system-health-shadow-process --type process --overwrite",
        },
        "worker": {
            "command": f"PREFECT_API_URL=http://127.0.0.1:4200/api {venv_prefect} worker start --pool system-health-shadow-process --type process --limit 1",
            "mode": "manual_or_transient",
        },
        "deployment_apply": {
            "command": f"PREFECT_API_URL=http://127.0.0.1:4200/api {venv_python} /srv/ai-server/trading/maintenance/prefect/apply_system_health_audit_shadow_deployment.py",
        },
        "manual_run": {
            "command": f"PREFECT_API_URL=http://127.0.0.1:4200/api {venv_prefect} deployment run system-health-audit-shadow/manual-shadow --param dry_run=false --watch",
        },
        "notes": [
            "This stack is manual-shadow only.",
            "No scheduler, no auto cutover, no hot path migration.",
        ],
    }


def main() -> int:
    contract = build_contract()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(contract, indent=2), encoding="utf-8")
    print(json.dumps({"written": str(OUT_PATH), "api_url": contract["api"]["url"], "work_pool": contract["work_pool"]["name"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

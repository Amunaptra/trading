from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

try:
    from prefect import flow, task
except ImportError:  # pragma: no cover - local skeleton must stay importable without Prefect installed
    def flow(*_args, **_kwargs):
        def decorator(fn):
            return fn
        return decorator

    def task(*_args, **_kwargs):
        def decorator(fn):
            return fn
        return decorator


ROOT = Path("/srv/ai-server/trading")
LOCAL_ROOT = Path(__file__).resolve().parents[3]
SERVICE_REGISTRY_SNAPSHOT = LOCAL_ROOT / "ui_layer" / "runtime" / "service_registry_snapshot.json"
DEFAULT_MANIFEST_DIR = LOCAL_ROOT / "maintenance" / "prefect" / "runtime"
WAVE2_PARITY_AUDIT = LOCAL_ROOT / "maintenance" / "prefect" / "runtime" / "wave2_parity_audit.json"


@dataclass(frozen=True)
class JobSpec:
    name: str
    wave: str
    command: list[str]
    cwd: str
    timeout_seconds: int
    expected_outputs: list[str]
    notes: str


WAVE_1_JOB_SPECS: dict[str, JobSpec] = {
    "jsonl_partition_mirror": JobSpec(
        name="jsonl_partition_mirror",
        wave="wave_1_safe_cold_path",
        command=[
            "/usr/bin/python3",
            "/srv/ai-server/trading/maintenance/scripts/partition_jsonl_incremental.py",
        ],
        cwd="/srv/ai-server/trading",
        timeout_seconds=180,
        expected_outputs=[
            "/srv/ai-server/trading/maintenance/reports/latest_jsonl_partition_mirror.json",
        ],
        notes="Read-only JSONL partition mirror. Safe first-wave bounded file job.",
    ),
    "duckdb_parquet_smoke": JobSpec(
        name="duckdb_parquet_smoke",
        wave="wave_1_safe_cold_path",
        command=[
            "/srv/ai-server/trading/research_lab/.venv/bin/python",
            "/srv/ai-server/trading/research_lab/scripts/build_duckdb_parquet_smoke_report.py",
            "&&",
            "/srv/ai-server/trading/research_lab/.venv/bin/python",
            "/srv/ai-server/trading/research_lab/scripts/build_data_lake_risk_router_impact_report.py",
        ],
        cwd="/srv/ai-server/trading",
        timeout_seconds=600,
        expected_outputs=[
            "/srv/ai-server/trading/research_lab/reports/duckdb_parquet_smoke_report.json",
            "/srv/ai-server/trading/research_lab/reports/data_lake_risk_router_impact_report.json",
        ],
        notes="Cold bounded report build. Mirrors current chained systemd service behavior.",
    ),
}

WAVE_2_JOB_SPECS: dict[str, JobSpec] = {
    "system_health_audit": JobSpec(
        name="system_health_audit",
        wave="wave_2_warm_review",
        command=[
            "/srv/ai-server/trading/ui_layer/scripts/system_health_audit.py",
        ],
        cwd="/srv/ai-server/trading",
        timeout_seconds=45,
        expected_outputs=[
            "/srv/ai-server/trading/ui_layer/runtime/system_health_report.json",
            "/srv/ai-server/trading/ui_layer/runtime/service_registry_snapshot.json",
        ],
        notes="Warm diagnostic one-shot. Dry-run candidate after parity proof.",
    ),
    "experimental_cycle": JobSpec(
        name="experimental_cycle",
        wave="wave_2_warm_review",
        command=[
            "/usr/bin/python3",
            "/srv/ai-server/trading/maintenance/prefect/flows/experimental_cycle_shadow_flow.py",
            "--dry-run",
        ],
        cwd="/srv/ai-server/trading",
        timeout_seconds=240,
        expected_outputs=[
            "/srv/ai-server/trading/signal_layer/runtime/experimental_plans.json",
            "/srv/ai-server/trading/signal_layer/runtime/experimental_summary.json",
        ],
        notes="Warm paper-state writer. Shadow path uses a non-blocking lock wrapper; live owner remains systemd.",
    ),
    "llm_lab_cycle": JobSpec(
        name="llm_lab_cycle",
        wave="wave_2_warm_review",
        command=[
            "/usr/bin/python3",
            "/srv/ai-server/trading/maintenance/prefect/flows/llm_lab_cycle_shadow_flow.py",
            "--dry-run",
        ],
        cwd="/srv/ai-server/trading",
        timeout_seconds=300,
        expected_outputs=[
            "/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/runtime/llm_signal_trader_status.json",
            "/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/runtime/llm_signals_latest.json",
        ],
        notes="Warm LLM paper cycle. Shadow path uses a non-blocking lock wrapper; live owner remains systemd.",
    ),
}

WAVE_JOB_SPECS: dict[str, dict[str, JobSpec]] = {
    "wave_1_safe_cold_path": WAVE_1_JOB_SPECS,
    "wave_2_warm_review": WAVE_2_JOB_SPECS,
}


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _candidate_names(snapshot: dict[str, Any], wave: str) -> list[str]:
    topo = snapshot.get("topology") or {}
    plan = topo.get("migration_plan") or {}
    key = "wave_1_candidates" if wave == "wave_1_safe_cold_path" else "wave_2_candidates"
    return [str(row.get("name")) for row in (plan.get(key) or []) if row.get("name")]


def _fallback_candidate_names(wave: str) -> list[str]:
    registry_script = LOCAL_ROOT / "maintenance" / "scripts" / "build_service_registry_snapshot.py"
    if not registry_script.exists():
        return []
    spec = importlib.util.spec_from_file_location("service_registry_snapshot", registry_script)
    if spec is None or spec.loader is None:
        return []
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    nodes = []
    for entry in module.UNIT_REGISTRY:
        nodes.append({
            "name": entry.get("name"),
            "group": entry.get("group"),
            "path": entry.get("path"),
            "criticality": entry.get("criticality"),
            "trigger_kind": module.orchestration_trigger_kind(entry),
            **module.recommended_control_plane(entry),
        })
    plan = module.build_migration_plan(nodes)
    key = "wave_1_candidates" if wave == "wave_1_safe_cold_path" else "wave_2_candidates"
    return [str(row.get("name")) for row in (plan.get(key) or []) if row.get("name")]

def default_manifest_path(wave: str) -> Path:
    filename = "wave1_manifest.json" if wave == "wave_1_safe_cold_path" else "wave2_manifest.json"
    return DEFAULT_MANIFEST_DIR / filename


def _ready_names_from_wave2_audit() -> list[str]:
    audit = _read_json(WAVE2_PARITY_AUDIT)
    if not audit:
        snapshot = _read_json(SERVICE_REGISTRY_SNAPSHOT)
        topo = snapshot.get("topology") or {}
        plan = topo.get("migration_plan") or {}
        audit = plan.get("wave_2_parity") or {}
    jobs = audit.get("jobs") or []
    names: list[str] = []
    for row in jobs:
        decision = ((row.get("migration_decision") or {}).get("decision") or "").strip()
        if decision == "ready_for_prefect_dry_run" and row.get("name"):
            names.append(str(row["name"]))
    return names


def build_manifest(wave: str, respect_audit: bool = False) -> dict[str, Any]:
    snapshot = _read_json(SERVICE_REGISTRY_SNAPSHOT)
    candidate_names = _candidate_names(snapshot, wave)
    if not candidate_names:
        candidate_names = _fallback_candidate_names(wave)
    if respect_audit and wave == "wave_2_warm_review":
        ready_names = set(_ready_names_from_wave2_audit())
        candidate_names = [name for name in candidate_names if name in ready_names]
    specs = WAVE_JOB_SPECS.get(wave, {})
    jobs = [asdict(specs[name]) for name in candidate_names if name in specs]
    return {
        "schema_version": "prefect_wave_manifest_v1",
        "source_snapshot": str(SERVICE_REGISTRY_SNAPSHOT),
        "wave": wave,
        "respect_audit": respect_audit,
        "dry_run_default": True,
        "jobs": jobs,
        "notes": [
            "Manifest is derived from the bounded control-plane snapshot.",
            "Hot runtime and path-triggered units stay outside workflow-orchestrator scope.",
            "This file is a migration scaffold, not a live cutover.",
            "When respect_audit=true, only audit-approved jobs remain in the manifest.",
        ],
    }


def write_manifest(path: Path, wave: str, respect_audit: bool = False) -> dict[str, Any]:
    manifest = build_manifest(wave, respect_audit=respect_audit)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


@task(name="run-bounded-job")
def run_job(job: dict[str, Any], dry_run: bool = True) -> dict[str, Any]:
    if dry_run:
        return {
            "name": job.get("name"),
            "status": "dry_run",
            "command": job.get("command"),
            "cwd": job.get("cwd"),
            "timeout_seconds": job.get("timeout_seconds"),
        }
    command = list(job.get("command") or [])
    if "&&" in command:
        script = " ".join(command)
        proc = subprocess.run(
            ["/bin/bash", "-lc", script],
            cwd=str(job.get("cwd") or ROOT),
            capture_output=True,
            text=True,
            timeout=int(job.get("timeout_seconds") or 600),
            check=False,
        )
    else:
        proc = subprocess.run(
            command,
            cwd=str(job.get("cwd") or ROOT),
            capture_output=True,
            text=True,
            timeout=int(job.get("timeout_seconds") or 600),
            check=False,
        )
    return {
        "name": job.get("name"),
        "status": "ok" if proc.returncode == 0 else "failed",
        "returncode": proc.returncode,
        "stdout_tail": (proc.stdout or "")[-800:],
        "stderr_tail": (proc.stderr or "")[-800:],
    }


@flow(name="bounded-batch-control-plane")
def run_wave(
    wave: str = "wave_1_safe_cold_path",
    manifest_path: str | None = None,
    dry_run: bool = True,
    respect_audit: bool = False,
) -> dict[str, Any]:
    manifest_file = Path(manifest_path) if manifest_path else default_manifest_path(wave)
    manifest = _read_json(manifest_file) if manifest_file.exists() else write_manifest(manifest_file, wave, respect_audit=respect_audit)
    jobs = manifest.get("jobs") or []
    results = [run_job(job, dry_run=dry_run) for job in jobs]
    return {
        "wave": manifest.get("wave"),
        "respect_audit": manifest.get("respect_audit", False),
        "job_count": len(jobs),
        "dry_run": dry_run,
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Bounded batch Prefect migration skeleton")
    parser.add_argument("--wave", default="wave_1_safe_cold_path", choices=sorted(WAVE_JOB_SPECS.keys()), help="Which migration wave to materialize")
    parser.add_argument("--manifest", default=None, help="Manifest output/input path")
    parser.add_argument("--write-manifest", action="store_true", help="Write manifest and exit")
    parser.add_argument("--dry-run", action="store_true", help="Run the wave in dry-run mode")
    parser.add_argument("--run", action="store_true", help="Run the wave using the manifest")
    parser.add_argument("--respect-audit", action="store_true", help="For waves with parity audits, keep only audit-approved jobs in the manifest")
    args = parser.parse_args()

    manifest_path = Path(args.manifest) if args.manifest else default_manifest_path(args.wave)
    if args.write_manifest:
        manifest = write_manifest(manifest_path, args.wave, respect_audit=args.respect_audit)
        print(json.dumps({"written": str(manifest_path), "wave": args.wave, "respect_audit": args.respect_audit, "job_count": len(manifest.get("jobs") or [])}, indent=2))
        return 0
    if args.run or args.dry_run:
        result = run_wave(
            wave=args.wave,
            manifest_path=str(manifest_path),
            dry_run=True if args.dry_run else False,
            respect_audit=args.respect_audit,
        )
        print(json.dumps(result, indent=2))
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

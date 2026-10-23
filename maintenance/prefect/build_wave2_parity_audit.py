from __future__ import annotations

import json
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/srv/ai-server/trading")
MANIFEST_PATH = ROOT / "maintenance/prefect/runtime/wave2_manifest.json"
OUT_PATH = ROOT / "maintenance/prefect/runtime/wave2_parity_audit.json"


WAVE2_JOBS: dict[str, dict[str, Any]] = {
    "system_health_audit": {
        "wave": "wave_2_warm_review",
        "scope": "user",
        "timer": "trading-system-health-audit.timer",
        "service": "trading-system-health-audit.service",
        "cwd": "/srv/ai-server/trading",
        "command": ["/srv/ai-server/trading/ui_layer/scripts/system_health_audit.py"],
        "timeout_seconds": 45,
        "expected_outputs": [
            "/srv/ai-server/trading/ui_layer/runtime/system_health_report.json",
            "/srv/ai-server/trading/ui_layer/runtime/service_registry_snapshot.json",
        ],
        "max_output_age_seconds": 180,
        "side_effect_class": "diagnostic_snapshot_writer",
        "migration_policy": "portable_candidate",
        "notes": "Warm diagnostic one-shot. No trading submission side effects.",
    },
    "experimental_cycle": {
        "wave": "wave_2_warm_review",
        "scope": "system",
        "timer": "signal-experimental-cycle.timer",
        "service": "signal-experimental-cycle.service",
        "cwd": "/srv/ai-server/trading/signal_layer",
        "command": [
            "/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/build_experimental_plans.py --max-plans 50",
            "/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/enrich_experimental_research_context.py --path runtime/experimental_plans.json",
            "/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/apply_experimental_research_policy_emulation.py --path runtime/experimental_plans.json --policy-plan /srv/ai-server/trading/research_lab/reports/shadow_policy_emulation_plan.json --cross-scope btc_context_x_flow_state_v2",
            "/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/filter_experimental_plans.py",
            "/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/enrich_experimental_continuation_score.py --path runtime/experimental_plans.json",
            "/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/apply_experimental_continuation_policy_emulation.py --path runtime/experimental_plans.json --policy-plan /srv/ai-server/trading/research_lab/reports/shadow_policy_emulation_plan.json",
            "/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/enrich_experimental_continuation_score.py --path runtime/experimental_blocked_plans.json",
            "/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/enrich_experimental_continuation_score.py --path runtime/experimental_relaxed_tp1_shadow_plans.json",
            "/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/apply_experimental_continuation_policy_emulation.py --path runtime/experimental_relaxed_tp1_shadow_plans.json --policy-plan /srv/ai-server/trading/research_lab/reports/shadow_policy_emulation_plan.json",
            "/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/run_shadow_tracker.py --plans runtime/experimental_plans.json --state runtime/experimental_positions.json --events data/experimental_events.jsonl --summary runtime/experimental_summary.json --closed-history data/experimental_closed_positions_history.jsonl --collector-url http://127.0.0.1:8000 --once",
            "/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/run_shadow_tracker.py --plans runtime/experimental_relaxed_tp1_shadow_plans.json --state runtime/experimental_relaxed_tp1_shadow_positions.json --events data/experimental_relaxed_tp1_shadow_events.jsonl --summary runtime/experimental_relaxed_tp1_shadow_summary.json --closed-history data/experimental_relaxed_tp1_shadow_closed_positions_history.jsonl --collector-url http://127.0.0.1:8000 --once",
        ],
        "timeout_seconds": 240,
        "expected_outputs": [
            "/srv/ai-server/trading/signal_layer/runtime/experimental_plans.json",
            "/srv/ai-server/trading/signal_layer/runtime/experimental_summary.json",
            "/srv/ai-server/trading/signal_layer/runtime/experimental_relaxed_tp1_shadow_summary.json",
        ],
        "max_output_age_seconds": 180,
        "side_effect_class": "paper_state_writer",
        "migration_policy": "defer_until_single_writer_lock_proven",
        "notes": "Warm paper/shadow state writer. Needs explicit single-writer guard before workflow cutover.",
    },
    "llm_lab_cycle": {
        "wave": "wave_2_warm_review",
        "scope": "user",
        "timer": "llm-signal-trader-lab.timer",
        "service": "llm-signal-trader-lab.service",
        "cwd": "/srv/ai-server/trading",
        "command": ["/usr/bin/python3 /srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py"],
        "timeout_seconds": 300,
        "expected_outputs": [
            "/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/runtime/llm_signal_trader_status.json",
            "/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/runtime/llm_signals_latest.json",
            "/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/runtime/paper_positions.json",
        ],
        "max_output_age_seconds": 30 * 60,
        "side_effect_class": "llm_and_paper_state_writer",
        "migration_policy": "defer_until_runtime_lock_and_model_health_contract",
        "notes": "Warm LLM paper cycle. External model latency and SQLite/paper state require stronger runtime contract before cutover.",
    },
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_systemctl(scope: str, args: list[str]) -> subprocess.CompletedProcess[str]:
    cmd = ["systemctl"]
    if scope == "user":
        cmd.append("--user")
    cmd.extend(args)
    return subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=8)


def parse_unit_text(text: str) -> dict[str, Any]:
    exec_starts: list[str] = []
    working_directory: str | None = None
    timeout_start_sec: str | None = None
    timer_fields: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("ExecStart="):
            exec_starts.append(line.split("=", 1)[1].strip())
        elif line.startswith("WorkingDirectory="):
            working_directory = line.split("=", 1)[1].strip()
        elif line.startswith("TimeoutStartSec="):
            timeout_start_sec = line.split("=", 1)[1].strip()
        elif line.startswith(("OnCalendar=", "OnBootSec=", "OnUnitActiveSec=", "OnUnitInactiveSec=", "AccuracySec=", "Persistent=")):
            key, value = line.split("=", 1)
            timer_fields[key] = value
    return {
        "exec_starts": exec_starts,
        "working_directory": working_directory,
        "timeout_start_sec": timeout_start_sec,
        "timer_fields": timer_fields,
    }


def systemctl_cat(scope: str, unit: str) -> tuple[str, str | None]:
    proc = run_systemctl(scope, ["cat", unit])
    if proc.returncode != 0:
        return "", (proc.stderr or proc.stdout or f"failed to cat {unit}").strip()
    return proc.stdout, None


def systemctl_show(scope: str, unit: str) -> dict[str, str]:
    props = [
        "ActiveState",
        "SubState",
        "Result",
        "ExecMainStatus",
        "ExecMainStartTimestamp",
        "InactiveEnterTimestamp",
        "ActiveEnterTimestamp",
        "NextElapseUSecRealtime",
        "LastTriggerUSec",
    ]
    proc = run_systemctl(scope, ["show", unit, *sum((["-p", p] for p in props), [])])
    data: dict[str, str] = {"ok": str(proc.returncode == 0), "unit": unit}
    for line in proc.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            data[key] = value
    if proc.returncode != 0:
        data["error"] = (proc.stderr or proc.stdout).strip()
    return data


def normalize_cmd(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).strip())


def file_meta(path_str: str) -> dict[str, Any]:
    path = Path(path_str)
    exists = path.exists()
    stat = path.stat() if exists else None
    age = None
    if stat is not None:
        age = max(0.0, time.time() - stat.st_mtime)
    return {
        "path": path_str,
        "exists": exists,
        "is_dir": path.is_dir() if exists else False,
        "size_bytes": stat.st_size if stat and path.is_file() else None,
        "age_seconds": round(age, 2) if age is not None else None,
    }


def write_manifest() -> dict[str, Any]:
    jobs = []
    for name, spec in WAVE2_JOBS.items():
        jobs.append({
            "name": name,
            "wave": spec["wave"],
            "scope": spec["scope"],
            "timer": spec["timer"],
            "service": spec["service"],
            "command": spec["command"],
            "cwd": spec["cwd"],
            "timeout_seconds": spec["timeout_seconds"],
            "expected_outputs": spec["expected_outputs"],
            "max_output_age_seconds": spec["max_output_age_seconds"],
            "side_effect_class": spec["side_effect_class"],
            "migration_policy": spec["migration_policy"],
            "notes": spec["notes"],
        })
    manifest = {
        "schema_version": "prefect_wave_manifest_v1",
        "wave": "wave_2_warm_review",
        "dry_run_default": True,
        "jobs": jobs,
        "notes": [
            "Wave 2 is audit-only. It does not imply scheduler cutover.",
            "Warm paper/state writers require single-writer proof before migration.",
        ],
    }
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def timer_schedule_class(timer_fields: dict[str, str]) -> str:
    if timer_fields.get("OnCalendar"):
        return "calendar_aligned"
    if timer_fields.get("OnUnitActiveSec") or timer_fields.get("OnUnitInactiveSec"):
        return "interval_after_run"
    return "unknown"


def migration_decision(name: str, issues: list[str], spec: dict[str, Any]) -> dict[str, Any]:
    if issues:
        return {
            "decision": "not_ready",
            "reason": "parity_or_output_contract_issue",
            "next_step": "fix listed issues before any workflow-orchestrator dry-run",
        }
    policy = str(spec.get("migration_policy") or "")
    if policy == "portable_candidate":
        return {
            "decision": "ready_for_prefect_dry_run",
            "reason": "bounded diagnostic writer with clean parity and fresh outputs",
            "next_step": "create dry-run Prefect deployment, keep systemd as live owner",
        }
    if name == "experimental_cycle":
        return {
            "decision": "defer",
            "reason": "paper state writer; needs single-writer lock and replay-safe state contract",
            "next_step": "add explicit lock/parity probe before orchestrator dry-run",
        }
    return {
        "decision": "defer",
        "reason": "LLM/model and paper lifecycle state need runtime lock plus model health contract",
        "next_step": "prove lock, model availability, SQLite/event output contract",
    }


def audit_job(job: dict[str, Any]) -> dict[str, Any]:
    name = str(job["name"])
    spec = WAVE2_JOBS[name]
    scope = str(spec["scope"])
    service_text, service_err = systemctl_cat(scope, str(spec["service"]))
    timer_text, timer_err = systemctl_cat(scope, str(spec["timer"]))
    service_parsed = parse_unit_text(service_text)
    timer_parsed = parse_unit_text(timer_text)
    service_state = systemctl_show(scope, str(spec["service"]))
    timer_state = systemctl_show(scope, str(spec["timer"]))

    expected_cmds = [normalize_cmd(cmd) for cmd in spec["command"]]
    observed_cmds = [normalize_cmd(cmd) for cmd in service_parsed.get("exec_starts") or []]
    outputs = [file_meta(path) for path in spec["expected_outputs"]]

    issues: list[str] = []
    if service_err:
        issues.append("service_cat_failed")
    if timer_err:
        issues.append("timer_cat_failed")
    if expected_cmds != observed_cmds:
        issues.append("execstart_mismatch")
    if normalize_cmd(spec["cwd"]) != normalize_cmd(service_parsed.get("working_directory") or ""):
        issues.append("cwd_mismatch")
    if timer_state.get("ActiveState") != "active":
        issues.append("timer_not_active")
    if service_state.get("Result") not in {"", "success"}:
        issues.append("service_result_not_success")
    if str(service_state.get("ExecMainStatus") or "0") != "0":
        issues.append("service_exec_status_nonzero")

    stale_outputs = []
    for meta in outputs:
        if not meta.get("exists"):
            issues.append(f"output_missing:{Path(str(meta.get('path'))).name}")
        elif meta.get("age_seconds") is not None and float(meta["age_seconds"]) > float(spec["max_output_age_seconds"]):
            stale_outputs.append(Path(str(meta.get("path"))).name)
    if stale_outputs:
        issues.append("output_stale:" + ",".join(stale_outputs))

    schedule = timer_schedule_class(timer_parsed.get("timer_fields") or {})
    return {
        "name": name,
        "scope": scope,
        "timer": spec["timer"],
        "service": spec["service"],
        "status": "ok" if not issues else "warn",
        "parity_ok": not issues,
        "issues": issues,
        "manifest_exec": expected_cmds,
        "systemd_exec": observed_cmds,
        "manifest_cwd": spec["cwd"],
        "systemd_cwd": service_parsed.get("working_directory"),
        "timeout_expected_seconds": spec["timeout_seconds"],
        "timeout_observed": service_parsed.get("timeout_start_sec"),
        "timer_schedule_class": schedule,
        "timer_fields": timer_parsed.get("timer_fields"),
        "service_state": service_state,
        "timer_state": timer_state,
        "expected_outputs": outputs,
        "side_effect_class": spec["side_effect_class"],
        "migration_policy": spec["migration_policy"],
        "migration_decision": migration_decision(name, issues, spec),
        "notes": spec["notes"],
    }


def build_report() -> dict[str, Any]:
    manifest = write_manifest()
    jobs = manifest.get("jobs") or []
    results = [audit_job(job) for job in jobs]
    ready = [row for row in results if row.get("migration_decision", {}).get("decision") == "ready_for_prefect_dry_run"]
    deferred = [row for row in results if row.get("migration_decision", {}).get("decision") == "defer"]
    blocked = [row for row in results if row.get("migration_decision", {}).get("decision") == "not_ready"]
    return {
        "schema_version": "prefect_wave2_parity_audit_v1",
        "updated_at": utc_now(),
        "wave": "wave_2_warm_review",
        "job_count": len(results),
        "parity_ok_count": sum(1 for row in results if row.get("parity_ok")),
        "parity_warn_count": sum(1 for row in results if not row.get("parity_ok")),
        "ready_for_dry_run_count": len(ready),
        "deferred_count": len(deferred),
        "not_ready_count": len(blocked),
        "overall": "ok" if results and not blocked else "warn" if results else "bad",
        "jobs": results,
        "notes": [
            "This is a parity and portability audit, not a live scheduler cutover.",
            "system_health_audit can move first as a dry-run candidate if parity remains clean.",
            "experimental_cycle and llm_lab_cycle remain systemd-owned until single-writer/runtime contracts are proven.",
        ],
    }


def main() -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report = build_report()
    OUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "written": str(OUT_PATH),
        "overall": report.get("overall"),
        "job_count": report.get("job_count"),
        "parity_ok_count": report.get("parity_ok_count"),
        "parity_warn_count": report.get("parity_warn_count"),
        "ready_for_dry_run_count": report.get("ready_for_dry_run_count"),
        "deferred_count": report.get("deferred_count"),
        "not_ready_count": report.get("not_ready_count"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

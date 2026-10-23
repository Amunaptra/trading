from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(os.environ.get("TRADING_ROOT", "/srv/ai-server/trading"))
OUT_PATH = ROOT / "maintenance/prefect/runtime/wave2_runtime_contract_probe.json"


JOBS: dict[str, dict[str, Any]] = {
    "experimental_cycle": {
        "scope": "system",
        "timer": "signal-experimental-cycle.timer",
        "service": "signal-experimental-cycle.service",
        "sources": [
            ROOT / "maintenance/prefect/flows/experimental_cycle_shadow_flow.py",
            ROOT / "signal_layer/scripts/build_experimental_plans.py",
            ROOT / "signal_layer/scripts/run_shadow_tracker.py",
            ROOT / "signal_layer/scripts/filter_experimental_plans.py",
        ],
        "outputs": [
            ROOT / "signal_layer/runtime/experimental_plans.json",
            ROOT / "signal_layer/runtime/experimental_summary.json",
            ROOT / "signal_layer/runtime/experimental_relaxed_tp1_shadow_summary.json",
        ],
        "state_files": [
            ROOT / "signal_layer/runtime/experimental_positions.json",
            ROOT / "signal_layer/runtime/experimental_relaxed_tp1_shadow_positions.json",
        ],
        "event_files": [
            ROOT / "signal_layer/data/experimental_events.jsonl",
            ROOT / "signal_layer/data/experimental_relaxed_tp1_shadow_events.jsonl",
        ],
        "max_output_age_seconds": 180,
        "process_patterns": [
            "build_experimental_plans.py",
            "run_shadow_tracker.py --plans runtime/experimental",
        ],
        "required_contracts": ["single_writer_lock", "replay_safe_state_contract"],
    },
    "llm_lab_cycle": {
        "scope": "user",
        "timer": "llm-signal-trader-lab.timer",
        "service": "llm-signal-trader-lab.service",
        "sources": [
            ROOT / "maintenance/prefect/flows/llm_lab_cycle_shadow_flow.py",
            ROOT / "research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py",
            ROOT / "research_lab/rooms/llm_signal_trader_lab/llm_lab/scripts/run_llm_lab_decision_once.py",
            ROOT / "research_lab/rooms/llm_signal_trader_lab/llm_lab/scripts/run_paper_lifecycle_once.py",
        ],
        "outputs": [
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_signal_trader_status.json",
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_signals_latest.json",
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/paper_positions.json",
        ],
        "state_files": [
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/paper_positions.json",
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_decisions.sqlite",
        ],
        "event_files": [
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_decision_events.jsonl",
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/paper_lifecycle_events.jsonl",
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/paper_orders.jsonl",
        ],
        "max_output_age_seconds": 30 * 60,
        "process_patterns": [
            "run_llm_signal_trader_once.py",
            "run_llm_lab_decision_once.py",
            "run_paper_lifecycle_once.py",
        ],
        "sqlite_files": [
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_decisions.sqlite",
        ],
        "required_contracts": ["runtime_lock", "model_health_contract", "paper_state_event_contract"],
    },
}


LOCK_TOKENS = (
    "flock",
    "fcntl",
    "portalocker",
    "FileLock",
    ".lock",
    "lockfile",
    "exclusive",
)
MODEL_HEALTH_TOKENS = (
    "model_health",
    "ollama",
    "model_available",
    "model_status",
    "health",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def run(cmd: list[str], timeout: int = 8) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=timeout)


def systemctl(scope: str, unit: str) -> dict[str, Any]:
    cmd = ["systemctl"]
    if scope == "user":
        cmd.append("--user")
    cmd.extend([
        "show",
        unit,
        "-p",
        "ActiveState",
        "-p",
        "SubState",
        "-p",
        "Result",
        "-p",
        "ExecMainStatus",
        "-p",
        "ExecMainStartTimestamp",
        "-p",
        "InactiveEnterTimestamp",
        "-p",
        "NextElapseUSecRealtime",
        "-p",
        "LastTriggerUSec",
    ])
    proc = run(cmd)
    data: dict[str, Any] = {"unit": unit, "scope": scope, "ok": proc.returncode == 0}
    for line in proc.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            data[key] = value
    if proc.returncode:
        data["error"] = (proc.stderr or proc.stdout).strip()
    return data


def file_info(path: Path) -> dict[str, Any]:
    exists = path.exists()
    stat = path.stat() if exists else None
    age = time.time() - stat.st_mtime if stat else None
    return {
        "path": str(path),
        "exists": exists,
        "size_bytes": stat.st_size if stat else None,
        "age_seconds": round(age, 3) if age is not None else None,
        "mtime": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat() if stat else None,
    }


def read_text_safe(path: Path, max_bytes: int = 600_000) -> str:
    if not path.exists() or not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:max_bytes]
    except OSError:
        return ""


def scan_sources(paths: list[Path]) -> dict[str, Any]:
    scans = []
    combined = ""
    for path in paths:
        text = read_text_safe(path)
        combined += "\n" + text
        scans.append({
            "path": str(path),
            "exists": path.exists(),
            "lock_tokens": sorted({token for token in LOCK_TOKENS if token in text}),
            "model_health_tokens": sorted({token for token in MODEL_HEALTH_TOKENS if token in text}),
        })
    return {
        "sources": scans,
        "has_lock_primitive": any(token in combined for token in LOCK_TOKENS),
        "has_model_health_reference": any(token in combined for token in MODEL_HEALTH_TOKENS),
    }


def process_matches(patterns: list[str]) -> list[dict[str, Any]]:
    proc = run(["pgrep", "-af", "|".join(re.escape(p) for p in patterns)])
    rows = []
    for line in proc.stdout.splitlines():
        if "build_wave2_runtime_contract_probe.py" in line:
            continue
        rows.append({"line": line})
    return rows


def sqlite_check(path: Path) -> dict[str, Any]:
    info = file_info(path)
    if not path.exists():
        return {**info, "integrity": "missing"}
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            return {**info, "integrity": row[0] if row else "no_result"}
        finally:
            conn.close()
    except Exception as exc:
        return {**info, "integrity": "error", "error": str(exc)}


def read_status(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"path": str(path), "exists": False}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"path": str(path), "exists": True, "parse_error": str(exc)}
    keys = [
        "status",
        "ok",
        "model",
        "model_name",
        "model_available",
        "last_run_at",
        "generated_at",
        "errors",
        "warnings",
    ]
    return {"path": str(path), "exists": True, "selected": {k: payload.get(k) for k in keys if k in payload}}


def evaluate_job(name: str, spec: dict[str, Any]) -> dict[str, Any]:
    output_rows = [file_info(Path(p)) for p in spec["outputs"]]
    stale = [
        row
        for row in output_rows
        if not row["exists"] or row.get("age_seconds") is None or row["age_seconds"] > spec["max_output_age_seconds"]
    ]
    source_scan = scan_sources([Path(p) for p in spec["sources"]])
    active_processes = process_matches(spec["process_patterns"])
    sqlite_rows = [sqlite_check(Path(p)) for p in spec.get("sqlite_files", [])]
    status_rows = [read_status(Path(p)) for p in spec["outputs"] if str(p).endswith("_status.json")]

    contracts = {
        "single_writer_lock": source_scan["has_lock_primitive"],
        "runtime_lock": source_scan["has_lock_primitive"],
        "model_health_contract": source_scan["has_model_health_reference"] and bool(status_rows),
        "paper_state_event_contract": all(Path(p).exists() for p in spec["state_files"] + spec["event_files"]),
        "replay_safe_state_contract": all(Path(p).exists() for p in spec["state_files"] + spec["event_files"]),
        "fresh_outputs": not stale,
        "sqlite_integrity_ok": all(row.get("integrity") == "ok" for row in sqlite_rows) if sqlite_rows else None,
    }
    missing = [key for key in spec["required_contracts"] if not contracts.get(key)]
    hard_failures = list(missing)
    if stale:
        hard_failures.append("stale_or_missing_outputs")
    if contracts.get("sqlite_integrity_ok") is False:
        hard_failures.append("sqlite_integrity_failed")

    decision = "ready_for_orchestrator_shadow_dry_run" if not hard_failures else "not_ready"
    return {
        "name": name,
        "decision": decision,
        "missing_contracts": missing,
        "hard_failures": hard_failures,
        "timer_state": systemctl(spec["scope"], spec["timer"]),
        "service_state": systemctl(spec["scope"], spec["service"]),
        "outputs": output_rows,
        "state_files": [file_info(Path(p)) for p in spec["state_files"]],
        "event_files": [file_info(Path(p)) for p in spec["event_files"]],
        "source_scan": source_scan,
        "active_process_matches": active_processes,
        "sqlite": sqlite_rows,
        "status_files": status_rows,
        "contracts": contracts,
    }


def main() -> int:
    rows = [evaluate_job(name, spec) for name, spec in JOBS.items()]
    ready = [row["name"] for row in rows if row["decision"] == "ready_for_orchestrator_shadow_dry_run"]
    payload = {
        "schema_version": "wave2_runtime_contract_probe_v1",
        "generated_at": utc_now(),
        "root": str(ROOT),
        "overall": "ok" if ready and len(ready) == len(rows) else "warn",
        "ready_count": len(ready),
        "not_ready_count": len(rows) - len(ready),
        "ready_jobs": ready,
        "jobs": rows,
        "interpretation": [
            "This probe is read-only and does not change systemd or Prefect ownership.",
            "A job is not eligible for orchestrator cutover until required runtime contracts are present.",
        ],
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({
        "written": str(OUT_PATH),
        "overall": payload["overall"],
        "ready_count": payload["ready_count"],
        "not_ready_count": payload["not_ready_count"],
        "ready_jobs": ready,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

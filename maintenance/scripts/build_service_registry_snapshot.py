#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/srv/ai-server/trading")
OUT = ROOT / "ui_layer/runtime/service_registry_snapshot.json"
WAVE1_PARITY_AUDIT_PATH = ROOT / "maintenance/prefect/runtime/wave1_parity_audit.json"
WAVE2_PARITY_AUDIT_PATH = ROOT / "maintenance/prefect/runtime/wave2_parity_audit.json"
ONESHOT_ACTIVITY_LINE_LIMIT = 5000
ISO_TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:\d{2})")

ONESHOT_ACTIVITY_REGISTRY = {
    "v4_strategy_ready_chain": {
        "log_path": ROOT / "execution_layer_v4/logs/signal_ready_chain.log",
        "success_markers": ["ENTRY-HOT-PATH done"],
        "skip_markers": {
            "lock-timeout": "entry_hot_path_lock_timeout",
        },
    },
    "v4_manage": {
        "log_path": ROOT / "execution_layer_v4/logs/manage.log",
        "success_markers": ["v4 manage done"],
        "skip_markers": {
            "skipped signal-ready-pending": "signal_ready_pending",
            "skipped write-lock-busy": "write_lock_busy",
        },
    },
    "v4_sync": {
        "log_path": ROOT / "execution_layer_v4/logs/sync.log",
        "success_markers": ["v4 sync done"],
        "skip_markers": {
            "skipped locked": "sync_lock_busy",
        },
    },
}


FLOW_REGISTRY = [
    {
        "name": "strategy_to_v4_submit",
        "label": "Strategy layer to V4 submit",
        "path": "hot",
        "criticality": "critical",
        "producer": "strategy_cycle",
        "consumer": "v4_strategy_ready_chain",
        "trigger": ROOT / "execution_layer_v4/runtime/strategy_v4_ready_at.txt",
        "inputs": [
            ROOT / "strategy_layer/runtime/strategy_plans.json",
            ROOT / "execution_layer_v4/runtime/strategy_v4_queue.json",
        ],
        "outputs": [
            {
                "path": ROOT / "execution_layer_v4/runtime/fast_exchange_snapshot.json",
                "mode": "state",
                "label": "last_strategy_trigger_exchange_snapshot",
            },
            {
                "path": ROOT / "execution_layer_v4/runtime/decision_report.json",
                "mode": "state",
                "label": "last_strategy_trigger_decision",
            },
            {
                "path": ROOT / "execution_layer_v4/runtime/execution_candidates.json",
                "mode": "state",
                "label": "last_strategy_trigger_candidates",
            },
            {
                "path": ROOT / "execution_layer_v4/runtime/entry_submit_result.json",
                "mode": "state",
                "label": "last_strategy_trigger_submit_result",
            },
            {
                "path": ROOT / "execution_layer_v4/runtime/latest_order_intent.json",
                "mode": "state",
                "required": False,
                "label": "last_submitted_intent_state",
            },
        ],
        "max_input_age_seconds": 2 * 60,
        "max_trigger_age_seconds": 0,
        "require_outputs_not_older_than_trigger": True,
    },
    {
        "name": "v4_lifecycle_protection",
        "label": "V4 lifecycle protection and profit lock",
        "path": "hot",
        "criticality": "critical",
        "producer": "v4_manage",
        "consumer": "v4_manage",
        "inputs": [
            {
                "path": ROOT / "execution_layer_v4/runtime/latest_order_intent.json",
                "mode": "state",
                "required": False,
                "label": "last_submitted_intent_state",
            },
            ROOT / "execution_layer_v4/runtime/positions_state.json",
        ],
        "outputs": [
            ROOT / "execution_layer_v4/runtime/lifecycle_reconcile.json",
            ROOT / "execution_layer_v4/runtime/profit_lock_mirror.json",
        ],
        "max_input_age_seconds": 10 * 60,
        "max_output_age_seconds": 3 * 60,
    },
    {
        "name": "v4_closed_trade_sync",
        "label": "V4 fills and closed-trade sync",
        "path": "hot",
        "criticality": "critical",
        "producer": "v4_sync",
        "consumer": "v4_sync",
        "inputs": [
            ROOT / "execution_layer_v4/runtime/order_intents.jsonl",
        ],
        "outputs": [
            ROOT / "execution_layer_v4/runtime/sync_activity.json",
            {
                "path": ROOT / "execution_layer_v4/runtime/closed_trades.jsonl",
                "mode": "state",
                "required": True,
                "label": "closed_trade_log_state",
            },
            {
                "path": ROOT / "execution_layer_v4/runtime/closed_trades_report.json",
                "mode": "state",
                "required": True,
                "label": "closed_trade_report_state",
            },
        ],
        "max_input_age_seconds": 24 * 60 * 60,
        "max_output_age_seconds": 10 * 60,
    },
    {
        "name": "health_and_registry",
        "label": "Health audit and orchestration registry",
        "path": "warm",
        "criticality": "critical",
        "producer": "system_health_audit",
        "consumer": "trading_ui",
        "inputs": [
            {
                "path": ROOT / "maintenance/scripts/build_service_registry_snapshot.py",
                "mode": "state",
                "required": True,
                "label": "registry_builder_script",
            },
        ],
        "outputs": [
            ROOT / "ui_layer/runtime/system_health_report.json",
            ROOT / "ui_layer/runtime/service_registry_snapshot.json",
        ],
        "max_input_age_seconds": 24 * 60 * 60,
        "max_output_age_seconds": 3 * 60,
    },
]


UNIT_REGISTRY = [
    {
        "name": "collector",
        "group": "collector",
        "path": "hot",
        "scope": "system",
        "service": "crypto-ws-collector.service",
        "criticality": "critical",
        "outputs": [ROOT / "ws_collector/runtime"],
        "notes": "Binance WS collector and local quote API.",
    },
    {
        "name": "collector_watchdog",
        "group": "collector",
        "path": "hot",
        "scope": "system",
        "timer": "ws-collector-watchdog.timer",
        "service": "ws-collector-watchdog.service",
        "criticality": "critical",
        "max_active_seconds": 45,
        "notes": "Collector watchdog one-shot.",
    },
    {
        "name": "signal_layer_cycle",
        "group": "signal",
        "path": "hot",
        "scope": "system",
        "timer": "signal-layer-cycle.timer",
        "service": "signal-layer-cycle.service",
        "criticality": "critical",
        "max_active_seconds": 240,
        "outputs": [
            ROOT / "signal_layer/runtime/latest_signals.json",
            ROOT / "signal_layer/runtime/tradeable_plans.json",
            ROOT / "signal_layer/runtime/trade_plans.json",
        ],
        "notes": "Main signal-layer cycle aligned to candle open.",
    },
    {
        "name": "strategy_cycle",
        "group": "strategy",
        "path": "hot",
        "scope": "user",
        "timer": "sweep-reclaim-fvg-strategy.timer",
        "service": "sweep-reclaim-fvg-strategy.service",
        "criticality": "critical",
        "max_active_seconds": 45,
        "outputs": [
            ROOT / "strategy_layer/runtime/strategy_observations.json",
            ROOT / "strategy_layer/runtime/strategy_plans.json",
            ROOT / "execution_layer_v4/runtime/strategy_v4_queue.json",
        ],
        "notes": "Sweep/reclaim + FVG strategy cycle and bounded V4 queue.",
    },

    {
        "name": "shadow_dashboard",
        "group": "shadow",
        "path": "warm",
        "scope": "system",
        "service": "signal-shadow-dashboard.service",
        "criticality": "critical",
        "notes": "Shadow dashboard web service.",
    },
    {
        "name": "trading_ui",
        "group": "ui",
        "path": "warm",
        "scope": "user",
        "service": "trading-ui-layer.service",
        "criticality": "critical",
        "restart_expected": "always",
        "max_restart_delay_seconds": 10,
        "notes": "Main trading hub Flask UI.",
    },
    {
        "name": "execution_v4_ui",
        "group": "ui",
        "path": "warm",
        "scope": "user",
        "service": "execution-layer-v4-ui.service",
        "criticality": "critical",
        "restart_expected": "always",
        "max_restart_delay_seconds": 10,
        "notes": "Execution V4 admin and operator UI.",
    },
    {
        "name": "shadow_tracker",
        "group": "shadow",
        "path": "warm",
        "scope": "system",
        "service": "signal-shadow-tracker.service",
        "criticality": "critical",
        "outputs": [ROOT / "signal_layer/runtime/shadow_summary.json"],
        "notes": "Shadow position tracker.",
    },
    {
        "name": "v4_strategy_ready_chain",
        "group": "v4_execution",
        "path": "hot",
        "scope": "user",
        "path_unit": "execution-layer-v4-strategy-ready.path",
        "service": "execution-layer-v4-strategy-ready.service",
        "criticality": "critical",
        "max_active_seconds": 45,
        "outputs": [
            ROOT / "execution_layer_v4/runtime/entry_submit_result.json",
            ROOT / "execution_layer_v4/runtime/latest_order_intent.json",
        ],
        "notes": "Dedicated strategy-ready path that bridges a changed tradeable queue to submit.",
    },
    {
        "name": "v4_manage",
        "group": "v4_execution",
        "path": "hot",
        "scope": "user",
        "timer": "execution-layer-v4-manage.timer",
        "service": "execution-layer-v4-manage.service",
        "criticality": "critical",
        "max_active_seconds": 240,
        "outputs": [
            ROOT / "execution_layer_v4/runtime/lifecycle_reconcile.json",
            ROOT / "execution_layer_v4/runtime/profit_lock_mirror.json",
            ROOT / "execution_layer_v4/runtime/fast_exchange_snapshot.json",
        ],
        "notes": "Open-position lifecycle/profit-lock/protection manager.",
    },
    {
        "name": "v4_sync",
        "group": "v4_execution",
        "path": "hot",
        "scope": "user",
        "timer": "execution-layer-v4-sync.timer",
        "service": "execution-layer-v4-sync.service",
        "criticality": "critical",
        "max_active_seconds": 180,
        "outputs": [
            ROOT / "execution_layer_v4/runtime/closed_trades.jsonl",
            ROOT / "execution_layer_v4/runtime/closed_trades_report.json",
        ],
        "notes": "Fill and closed-trade synchronization.",
    },
    {
        "name": "v4_symbol_settings",
        "group": "v4_execution",
        "path": "hot",
        "scope": "user",
        "timer": "execution-layer-v4-symbol-settings.timer",
        "service": "execution-layer-v4-symbol-settings.service",
        "criticality": "critical",
        "max_active_seconds": 40,
        "notes": "Prepare margin/leverage state before submit.",
    },
    {
        "name": "v4_position_margin",
        "group": "v4_execution",
        "path": "hot",
        "scope": "user",
        "timer": "execution-layer-v4-position-margin.timer",
        "service": "execution-layer-v4-position-margin.service",
        "criticality": "normal",
        "max_active_seconds": 40,
        "outputs": [ROOT / "execution_layer_v4/runtime/position_margin_events.jsonl"],
        "notes": "Isolated margin reconciliation.",
    },
    {
        "name": "system_health_audit",
        "group": "diagnostics",
        "path": "warm",
        "scope": "user",
        "timer": "trading-system-health-audit.timer",
        "service": "trading-system-health-audit.service",
        "criticality": "critical",
        "max_active_seconds": 45,
        "outputs": [ROOT / "ui_layer/runtime/system_health_report.json"],
        "notes": "Existing health audit.",
    },
    {
        "name": "jsonl_partition_mirror",
        "group": "maintenance",
        "path": "cold",
        "scope": "user",
        "timer": "trading-jsonl-partition-mirror.timer",
        "service": "trading-jsonl-partition-mirror.service",
        "criticality": "normal",
        "max_active_seconds": 600,
        "notes": "Read-only JSONL partition mirror.",
    },
    {
        "name": "duckdb_parquet_smoke",
        "group": "maintenance",
        "path": "cold",
        "scope": "user",
        "timer": "trading-duckdb-parquet-smoke.timer",
        "service": "trading-duckdb-parquet-smoke.service",
        "criticality": "normal",
        "max_active_seconds": 600,
        "notes": "DuckDB/parquet smoke and reports.",
    },
    {
        "name": "project_memory_index",
        "group": "memory",
        "path": "cold",
        "scope": "user",
        "path_unit": "project-memory-index.path",
        "service": "project-memory-index.service",
        "criticality": "normal",
        "max_active_seconds": 900,
        "notes": "Project-memory embedding index, path-triggered when available.",
    },
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json_file(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def env_for_scope(scope: str) -> dict[str, str]:
    env = os.environ.copy()
    if scope == "user":
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    return env


def run_systemctl(scope: str, args: list[str], timeout: float = 5.0) -> dict[str, Any]:
    cmd = ["systemctl"]
    if scope == "user":
        cmd.append("--user")
    cmd.extend(args)
    try:
        proc = subprocess.run(
            cmd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            env=env_for_scope(scope),
        )
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr.strip(),
        }
    except Exception as exc:
        return {"ok": False, "returncode": -1, "stdout": "", "stderr": str(exc)}


def parse_show(stdout: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for line in stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            data[key] = value
    return data


def show_unit(scope: str, unit: str | None) -> dict[str, Any] | None:
    if not unit:
        return None
    props = [
        "Id",
        "LoadState",
        "ActiveState",
        "SubState",
        "Result",
        "ExecMainCode",
        "ExecMainStatus",
        "FragmentPath",
        "UnitFileState",
        "ActiveEnterTimestamp",
        "ExecMainStartTimestamp",
        "InactiveEnterTimestamp",
        "LastTriggerUSec",
        "NextElapseUSecRealtime",
        "NextElapseUSecMonotonic",
        "TriggerLimitIntervalUSec",
        "Restart",
        "RestartUSec",
        "StartLimitIntervalUSec",
        "StartLimitBurst",
        "Triggers",
        "TriggeredBy",
        "NRestarts",
    ]
    res = run_systemctl(scope, ["show", unit, *sum((["-p", p] for p in props), [])])
    data = parse_show(res.get("stdout", ""))
    data.update({"ok": bool(res.get("ok")), "unit": unit})
    if not res.get("ok"):
        data["error"] = res.get("stderr") or res.get("stdout")
    return data


def timestamp_age_seconds(value: str | None) -> float | None:
    if not value or value in {"n/a", "-"}:
        return None
    try:
        proc = subprocess.run(["date", "-d", value, "+%s"], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=2)
        if proc.returncode != 0:
            return None
        return max(0.0, time.time() - float(proc.stdout.strip()))
    except Exception:
        return None


def normalize_log_timestamp(text: str) -> str | None:
    match = ISO_TS_RE.search(text)
    if not match:
        return None
    value = match.group(0).replace(",", ".")
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return value


def file_meta(path: Path) -> dict[str, Any]:
    exists = path.exists()
    stat = path.stat() if exists else None
    age = max(0.0, time.time() - stat.st_mtime) if stat else None
    return {
        "path": str(path),
        "exists": exists,
        "is_dir": path.is_dir() if exists else False,
        "size_bytes": stat.st_size if stat and path.is_file() else None,
        "mtime": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat() if stat else None,
        "mtime_epoch": stat.st_mtime if stat else None,
        "age_seconds": round(age, 2) if age is not None else None,
    }


def read_tail_lines(path: Path, max_lines: int = ONESHOT_ACTIVITY_LINE_LIMIT) -> list[str]:
    if not path.exists():
        return []
    try:
        return path.read_text(encoding="utf-8", errors="ignore").splitlines()[-max_lines:]
    except Exception:
        return []


def parse_oneshot_activity(name: str, service: dict[str, Any] | None) -> dict[str, Any] | None:
    cfg = ONESHOT_ACTIVITY_REGISTRY.get(name)
    if not cfg:
        return None
    log_path = Path(cfg["log_path"])
    lines = read_tail_lines(log_path)
    activity: dict[str, Any] = {
        "log_path": str(log_path),
        "log_exists": log_path.exists(),
        "last_success_at": None,
        "last_failure_at": None,
        "last_failure_reason": None,
        "last_skip_at": None,
        "last_skip_reason": None,
        "last_event_kind": None,
        "last_event_at": None,
        "last_success_age_seconds": None,
        "last_skip_age_seconds": None,
        "last_failure_age_seconds": None,
    }

    for line in reversed(lines):
        ts = normalize_log_timestamp(line)
        if activity["last_success_at"] is None and any(marker in line for marker in cfg.get("success_markers", [])):
            activity["last_success_at"] = ts
            activity["last_success_age_seconds"] = age_seconds_from_text(ts)
            if activity["last_event_kind"] is None:
                activity["last_event_kind"] = "success"
                activity["last_event_at"] = ts
        if activity["last_skip_at"] is None:
            for marker, reason in cfg.get("skip_markers", {}).items():
                if marker in line:
                    activity["last_skip_at"] = ts
                    activity["last_skip_reason"] = reason
                    activity["last_skip_age_seconds"] = age_seconds_from_text(ts)
                    if activity["last_event_kind"] is None:
                        activity["last_event_kind"] = "skip"
                        activity["last_event_at"] = ts
                    break
        if activity["last_success_at"] and activity["last_skip_at"]:
            break

    if service:
        result = str(service.get("Result") or "")
        active = str(service.get("ActiveState") or "")
        sub = str(service.get("SubState") or "")
        exec_status = str(service.get("ExecMainStatus") or "")
        if result not in {"", "success"} or active == "failed" or sub == "failed" or exec_status not in {"", "0"}:
            failure_ts = service.get("InactiveEnterTimestamp") or service.get("ExecMainStartTimestamp") or service.get("ActiveEnterTimestamp")
            activity["last_failure_at"] = failure_ts
            activity["last_failure_reason"] = f"systemd_result:{active}/{sub}/result={result}/exec={exec_status}"
            activity["last_failure_age_seconds"] = timestamp_age_seconds(failure_ts)
            if activity["last_event_kind"] is None or (
                activity["last_event_at"] is not None
                and timestamp_age_seconds(failure_ts) is not None
                and activity.get("last_success_age_seconds") is not None
                and float(activity["last_failure_age_seconds"]) < float(activity["last_success_age_seconds"])
            ):
                activity["last_event_kind"] = "failure"
                activity["last_event_at"] = failure_ts

    return activity


def age_seconds_from_text(value: str | None) -> float | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return round(max(0.0, (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).total_seconds()), 2)
    except Exception:
        return None


def normalize_artifact_spec(item: Any) -> dict[str, Any]:
    if isinstance(item, dict):
        spec = dict(item)
    else:
        spec = {"path": item}
    spec["path"] = str(spec["path"])
    spec.setdefault("mode", "fresh")
    spec.setdefault("required", True)
    return spec


def classify_unit_failure(issues: list[str]) -> tuple[str, str, str]:
    text = " | ".join(issues)
    if "restart_policy_mismatch:" in text or "restart_delay_too_high:" in text:
        return (
            "service_restart_policy",
            "manual_fix",
            "Inspect service unit Restart/RestartUSec policy and align it with expected self-healing behavior.",
        )
    if "service_result:" in text or "service_unexpected_state:" in text:
        return (
            "service_execution_fault",
            "auto_restart_or_manual_fix",
            "Inspect the service log and last Result/ExecMainStatus; restart may recover but root cause should be fixed.",
        )
    if "service_long_activating:" in text:
        return (
            "service_stuck_activating",
            "manual_fix",
            "Service exceeded bounded activation time; inspect hot-path step timing or blocking downstream dependency.",
        )
    if "timer_not_active:" in text or "timer_next_elapse_missing:" in text:
        return (
            "timer_schedule_fault",
            "manual_fix",
            "Inspect timer enablement, next elapse metadata, and any path/timer scheduling drift.",
        )
    if "path_unexpected_state:" in text or "path_not_loaded:" in text:
        return (
            "path_trigger_fault",
            "manual_fix",
            "Inspect systemd path trigger state and the filesystem marker that should wake the one-shot.",
        )
    if "long_running_service_not_active:" in text:
        return (
            "long_running_service_down",
            "auto_restart_or_manual_fix",
            "Long-running service is down; inspect logs and ensure restart policy is active and effective.",
        )
    if "service_not_loaded:" in text or "timer_not_loaded:" in text:
        return (
            "unit_definition_fault",
            "manual_fix",
            "Unit file is not loaded; inspect installation path, daemon-reload state, and user/system scope.",
        )
    return (
        "unclassified_unit_fault",
        "manual_triage",
        "Inspect unit issues directly and add a more specific failure-class mapping if this repeats.",
    )


def assess(entry: dict[str, Any], timer: dict[str, Any] | None, service: dict[str, Any] | None, path_unit: dict[str, Any] | None) -> tuple[str, list[str]]:
    issues: list[str] = []
    status = "ok"
    criticality = entry.get("criticality")

    for kind, unit in (("timer", timer), ("service", service), ("path", path_unit)):
        if unit and unit.get("LoadState") not in {None, "loaded"}:
            issues.append(f"{kind}_not_loaded:{unit.get('LoadState')}")

    if timer:
        if timer.get("ActiveState") != "active":
            issues.append(f"timer_not_active:{timer.get('ActiveState')}/{timer.get('SubState')}")
        has_next = bool(timer.get("NextElapseUSecRealtime") or timer.get("NextElapseUSecMonotonic"))
        service_active = service.get("ActiveState") if service else None
        if timer.get("ActiveState") == "active" and not has_next and service_active == "activating":
            svc_state = service.get("ActiveState") if service else None
            svc_sub = service.get("SubState") if service else None
            issues.append(f"timer_next_elapse_missing:service={svc_state}/{svc_sub}")

    if path_unit and path_unit.get("LoadState") == "loaded" and path_unit.get("ActiveState") not in {"active", "inactive"}:
        issues.append(f"path_unexpected_state:{path_unit.get('ActiveState')}/{path_unit.get('SubState')}")

    if service:
        active = service.get("ActiveState")
        sub = service.get("SubState")
        result = service.get("Result")
        if active == "failed" or result not in {"", "success"}:
            issues.append(f"service_result:{active}/{sub}/result={result}")
        if active == "activating":
            age = timestamp_age_seconds(service.get("ExecMainStartTimestamp") or service.get("ActiveEnterTimestamp"))
            max_active = float(entry.get("max_active_seconds") or 0)
            if max_active and age is not None and age > max_active:
                issues.append(f"service_long_activating:{round(age, 1)}s_gt_{int(max_active)}s")
        elif timer and active not in {"inactive", "active"}:
            issues.append(f"service_unexpected_state:{active}/{sub}")
        elif not timer and not path_unit and active != "active":
            issues.append(f"long_running_service_not_active:{active}/{sub}")
        restart_expected = entry.get("restart_expected")
        if restart_expected and not timer and not path_unit and active == "active":
            actual_restart = str(service.get("Restart") or "")
            if actual_restart != str(restart_expected):
                issues.append(f"restart_policy_mismatch:{actual_restart}_expected_{restart_expected}")
            restart_usec = str(service.get("RestartUSec") or "")
            max_restart_delay_seconds = float(entry.get("max_restart_delay_seconds") or 0)
            if max_restart_delay_seconds and restart_usec.endswith("s"):
                try:
                    delay = float(restart_usec[:-1])
                except Exception:
                    delay = None
                if delay is not None and delay > max_restart_delay_seconds:
                    issues.append(f"restart_delay_too_high:{delay}s_gt_{int(max_restart_delay_seconds)}s")

    if issues:
        status = "critical" if criticality == "critical" else "warn"
    return status, issues


def path_status(path: Path, max_age_seconds: int | float | None) -> dict[str, Any]:
    meta = file_meta(path)
    status = "ok"
    issue = None
    if not meta["exists"]:
        status = "missing"
        issue = "missing"
    elif max_age_seconds and meta.get("age_seconds") is not None and float(meta["age_seconds"]) > float(max_age_seconds):
        status = "stale"
        issue = f"stale_{meta['age_seconds']}s_gt_{int(max_age_seconds)}s"
    return {**meta, "status": status, "issue": issue, "max_age_seconds": max_age_seconds}


def artifact_status(item: Any, default_max_age_seconds: int | float | None) -> dict[str, Any]:
    spec = normalize_artifact_spec(item)
    path = Path(spec["path"])
    mode = str(spec.get("mode") or "fresh")
    required = bool(spec.get("required", True))
    max_age_seconds = spec.get("max_age_seconds", default_max_age_seconds)
    meta = file_meta(path)
    status = "ok"
    issue = None

    if not meta["exists"]:
        if required:
            status = "missing"
            issue = "missing"
        else:
            status = "optional_missing"
    elif mode == "fresh" and max_age_seconds and meta.get("age_seconds") is not None and float(meta["age_seconds"]) > float(max_age_seconds):
        status = "stale"
        issue = f"stale_{meta['age_seconds']}s_gt_{int(max_age_seconds)}s"

    return {
        **meta,
        "status": status,
        "issue": issue,
        "max_age_seconds": max_age_seconds,
        "mode": mode,
        "required": required,
        "label": spec.get("label"),
    }


def classify_flow_failure(root_cause: str, issues: list[str]) -> tuple[str, str]:
    if root_cause == "producer_unit_unhealthy":
        return ("flow_upstream_unit_fault", "Inspect producer unit health and its last successful run/output.")
    if root_cause == "consumer_unit_unhealthy":
        return ("flow_consumer_unit_fault", "Inspect consumer unit state, restart behavior, and last failure reason.")
    if root_cause == "trigger_missing_or_stale":
        return ("flow_trigger_fault", "Inspect trigger marker freshness and the upstream writer that should create it.")
    if root_cause == "input_missing_or_stale":
        return ("flow_input_stale", "Inspect upstream output ownership and whether the producer is writing bounded fresh artifacts.")
    if root_cause == "output_missing_or_stale":
        return ("flow_output_stale", "Inspect consumer completion and whether expected runtime outputs were written after the trigger.")
    return ("flow_unclassified_fault", "Inspect flow issues directly and add a more specific failure-class mapping if this repeats.")


def unit_ref(rows_by_name: dict[str, dict[str, Any]], name: str | None) -> dict[str, Any] | None:
    if not name:
        return None
    row = rows_by_name.get(str(name))
    if not row:
        return None
    return {
        "name": row.get("name"),
        "status": row.get("status"),
        "issues": row.get("issues") or [],
        "group": row.get("group"),
        "path": row.get("path"),
    }


def evaluate_flow(flow: dict[str, Any], rows_by_name: dict[str, dict[str, Any]]) -> dict[str, Any]:
    inputs = [artifact_status(p, flow.get("max_input_age_seconds")) for p in flow.get("inputs", [])]
    outputs = [artifact_status(p, flow.get("max_output_age_seconds")) for p in flow.get("outputs", [])]
    trigger_max_age = flow.get("max_trigger_age_seconds", flow.get("max_input_age_seconds"))
    trigger = path_status(Path(flow["trigger"]), trigger_max_age) if flow.get("trigger") else None
    producer = unit_ref(rows_by_name, flow.get("producer"))
    consumer = unit_ref(rows_by_name, flow.get("consumer"))

    issues: list[str] = []
    root_cause = "none"
    fix_hint = "flow_ok"

    producer_bad = bool(producer and producer.get("status") != "ok")
    consumer_bad = bool(consumer and consumer.get("status") != "ok")
    input_bad = [x for x in inputs if x.get("status") in {"missing", "stale"}]
    output_bad = [x for x in outputs if x.get("status") in {"missing", "stale"}]
    if flow.get("require_outputs_not_older_than_trigger") and trigger and trigger.get("mtime_epoch"):
        trigger_mtime = float(trigger["mtime_epoch"])
        for output in outputs:
            output_mtime = output.get("mtime_epoch")
            if output.get("required") and output_mtime is not None and float(output_mtime) < trigger_mtime:
                output["status"] = "stale"
                output["issue"] = f"older_than_trigger_{round(trigger_mtime - float(output_mtime), 3)}s"
                output_bad.append(output)
    trigger_bad = bool(trigger and trigger.get("status") != "ok")

    if producer_bad:
        root_cause = "producer_unit_unhealthy"
        issues.extend(f"producer:{x}" for x in (producer.get("issues") or []))
        fix_hint = f"inspect_unit:{producer.get('name')}"
    elif trigger_bad:
        root_cause = "trigger_missing_or_stale"
        issues.append(f"trigger:{trigger.get('issue')}")
        fix_hint = "inspect_path_trigger_and_signal_ready_marker"
    elif input_bad:
        root_cause = "input_missing_or_stale"
        issues.extend(f"input:{Path(x['path']).name}:{x.get('issue')}" for x in input_bad)
        fix_hint = f"inspect_producer:{flow.get('producer')}"
    elif consumer_bad:
        root_cause = "consumer_unit_unhealthy"
        issues.extend(f"consumer:{x}" for x in (consumer.get("issues") or []))
        fix_hint = f"inspect_unit:{consumer.get('name')}"
    elif output_bad:
        root_cause = "output_missing_or_stale"
        issues.extend(f"output:{Path(x['path']).name}:{x.get('issue')}" for x in output_bad)
        fix_hint = f"inspect_consumer_or_writer:{flow.get('consumer')}"

    status = "ok"
    if issues:
        status = "critical" if flow.get("criticality") == "critical" else "warn"
    failure_class, runbook_hint = classify_flow_failure(root_cause, issues)

    return {
        "name": flow.get("name"),
        "label": flow.get("label"),
        "path": flow.get("path"),
        "criticality": flow.get("criticality"),
        "status": status,
        "root_cause": root_cause,
        "fix_hint": fix_hint,
        "failure_class": failure_class,
        "recovery_mode": "manual_fix",
        "runbook_hint": runbook_hint,
        "issues": issues,
        "producer": producer,
        "consumer": consumer,
        "trigger": trigger,
        "inputs": inputs,
        "outputs": outputs,
    }


def orchestration_trigger_kind(entry: dict[str, Any]) -> str:
    if entry.get("path_unit"):
        return "path"
    if entry.get("timer"):
        return "timer"
    return "service"


def recommended_control_plane(entry: dict[str, Any]) -> dict[str, str]:
    trigger_kind = orchestration_trigger_kind(entry)
    criticality = str(entry.get("criticality") or "")
    group = str(entry.get("group") or "")
    path = str(entry.get("path") or "")
    if trigger_kind == "service":
        return {
            "runtime_class": "long_running_daemon",
            "live_owner": "systemd",
            "future_target": "systemd",
            "migration_phase": "phase_0_keep_runtime",
        }
    if trigger_kind == "path":
        return {
            "runtime_class": "path_watcher",
            "live_owner": "systemd",
            "future_target": "systemd_or_event_sidecar",
            "migration_phase": "phase_1_path_review",
        }
    if path == "hot":
        return {
            "runtime_class": "hot_cycle_oneshot",
            "live_owner": "systemd_timer",
            "future_target": "systemd_until_bus_proven",
            "migration_phase": "phase_0_keep_hot_path",
        }
    if path == "cold" or group == "maintenance":
        return {
            "runtime_class": "bounded_batch_oneshot",
            "live_owner": "systemd_timer",
            "future_target": "prefect_candidate",
            "migration_phase": "phase_2_prefect_candidate",
            "migration_wave": "wave_1_safe_cold_path",
        }
    if path == "warm":
        return {
            "runtime_class": "bounded_warm_oneshot",
            "live_owner": "systemd_timer",
            "future_target": "prefect_candidate",
            "migration_phase": "phase_2_prefect_candidate",
            "migration_wave": "wave_2_warm_review",
        }
    return {
        "runtime_class": "timer_oneshot",
        "live_owner": "systemd_timer",
        "future_target": "systemd_timer_review",
        "migration_phase": "phase_1_timer_review",
        "migration_wave": "review_required",
    }


def build_migration_plan(nodes: list[dict[str, Any]]) -> dict[str, Any]:
    prefect_candidates = [
        node for node in nodes
        if node.get("future_target") == "prefect_candidate"
    ]
    wave_1 = sorted(
        [
            node for node in prefect_candidates
            if node.get("migration_wave") == "wave_1_safe_cold_path"
        ],
        key=lambda node: (str(node.get("criticality") or ""), str(node.get("name") or "")),
    )
    wave_2 = sorted(
        [
            node for node in prefect_candidates
            if node.get("migration_wave") == "wave_2_warm_review"
        ],
        key=lambda node: (str(node.get("criticality") or ""), str(node.get("name") or "")),
    )
    phase_counts: dict[str, int] = {}
    target_counts: dict[str, int] = {}
    wave_counts: dict[str, int] = {}
    for node in nodes:
        phase = str(node.get("migration_phase") or "unknown")
        target = str(node.get("future_target") or "unknown")
        wave = str(node.get("migration_wave") or "none")
        phase_counts[phase] = phase_counts.get(phase, 0) + 1
        target_counts[target] = target_counts.get(target, 0) + 1
        wave_counts[wave] = wave_counts.get(wave, 0) + 1

    def compact_row(node: dict[str, Any]) -> dict[str, Any]:
        return {
            "name": node.get("name"),
            "group": node.get("group"),
            "path": node.get("path"),
            "criticality": node.get("criticality"),
            "runtime_class": node.get("runtime_class"),
            "future_target": node.get("future_target"),
            "migration_phase": node.get("migration_phase"),
            "migration_wave": node.get("migration_wave"),
            "trigger_kind": node.get("trigger_kind"),
            "status": node.get("status"),
            "notes": node.get("notes"),
        }

    return {
        "current_runtime_orchestrator": "systemd",
        "target_workflow_orchestrator": "prefect_for_bounded_batches_only",
        "phase_counts": phase_counts,
        "target_counts": target_counts,
        "wave_counts": wave_counts,
        "wave_0_hot_path_stabilization": [
            compact_row(node)
            for node in nodes
            if node.get("path") == "hot" and str(node.get("group") or "") in {"market_data", "signal", "v4_execution"}
        ],
        "wave_1_candidates": [compact_row(node) for node in wave_1[:12]],
        "wave_2_candidates": [compact_row(node) for node in wave_2[:12]],
        "wave_1_parity": read_json_file(WAVE1_PARITY_AUDIT_PATH),
        "wave_2_parity": read_json_file(WAVE2_PARITY_AUDIT_PATH),
        "notes": [
            "Wave 0 is hot-path stabilization: collector, signal, and V4 execution stay on systemd while state, ownership, overlap, stale-read, and protection invariants are hardened.",
            "Hot trading runtime remains on systemd timers; it is not a Prefect target until a separate event-bus/runtime parity program is proven.",
            "Wave 1 is limited to cold bounded maintenance jobs with clear file ownership and no live trading side effects.",
            "Wave 2 contains warm one-shots that can move only after Wave 1 proves parity, bounded runtime, and observability.",
            "Path units and long-running daemons are not workflow-orchestrator migration targets.",
        ],
    }


def build_orchestration_topology(rows_by_name: dict[str, dict[str, Any]], flows: list[dict[str, Any]]) -> dict[str, Any]:
    nodes: list[dict[str, Any]] = []
    for entry in UNIT_REGISTRY:
        row = rows_by_name.get(str(entry.get("name"))) or {}
        nodes.append({
            "name": entry.get("name"),
            "group": entry.get("group"),
            "path": entry.get("path"),
            "scope": entry.get("scope"),
            "criticality": entry.get("criticality"),
            "trigger_kind": orchestration_trigger_kind(entry),
            **recommended_control_plane(entry),
            "timer": entry.get("timer"),
            "path_unit": entry.get("path_unit"),
            "service": entry.get("service"),
            "status": row.get("status"),
            "failure_class": row.get("failure_class"),
            "producer_outputs": [str(p) for p in (entry.get("outputs") or [])],
            "notes": entry.get("notes"),
        })

    hot_path = [
        "collector",
        "signal_layer_cycle",
        "strategy_cycle",
        "v4_strategy_ready_chain",
        "v4_manage",
        "v4_sync",
    ]
    supporting_paths = {
        "warm": [

            "shadow_dashboard",
            "shadow_tracker",
            "system_health_audit",
        ],
        "cold": [
            "jsonl_partition_mirror",
            "duckdb_parquet_smoke",
            "project_memory_index",
        ],
    }

    return {
        "runtime_orchestrator": "systemd",
        "execution_model": "systemd timers/path units with bounded runtime snapshots",
        "migration_guidance": {
            "wave_0_hot_path_stabilization": "collector_signal_v4_stay_on_systemd_with_stronger_invariants",
            "long_running_daemons": "keep_on_systemd",
            "hot_cycle_oneshots": "keep_on_systemd_until_event_bus_is_proven",
            "bounded_batch_oneshots": "prefect_candidate",
            "path_watchers": "keep_on_systemd_or_move_to_sidecar_only_after_runtime_parity",
        },
        "hot_path_order": [name for name in hot_path if name in rows_by_name],
        "supporting_paths": supporting_paths,
        "flow_names": [str(flow.get("name")) for flow in flows],
        "nodes": nodes,
        "migration_plan": build_migration_plan(nodes),
        "notes": "Systemd remains the live orchestrator. This topology snapshot is a bounded control-plane view, not a second scheduler.",
    }


def build_snapshot() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for entry in UNIT_REGISTRY:
        scope = str(entry.get("scope") or "system")
        timer = show_unit(scope, entry.get("timer"))
        service = show_unit(scope, entry.get("service"))
        path_unit = show_unit(scope, entry.get("path_unit"))
        outputs = [file_meta(Path(p)) for p in entry.get("outputs", [])]
        status, issues = assess(entry, timer, service, path_unit)
        failure_class, recovery_mode, runbook_hint = classify_unit_failure(issues)
        activity = parse_oneshot_activity(str(entry.get("name")), service)
        rows.append({
            "name": entry.get("name"),
            "group": entry.get("group"),
            "path": entry.get("path"),
            "scope": scope,
            "criticality": entry.get("criticality"),
            "status": status,
            "issues": issues,
            "failure_class": failure_class if issues else "none",
            "recovery_mode": recovery_mode if issues else "healthy",
            "runbook_hint": runbook_hint if issues else "healthy",
            "activity": activity,
            "timer": timer,
            "service": service,
            "path_unit": path_unit,
            "outputs": outputs,
            "notes": entry.get("notes"),
        })

    rows_by_name = {str(row.get("name")): row for row in rows}
    flows = [evaluate_flow(flow, rows_by_name) for flow in FLOW_REGISTRY]

    counts = {
        "total": len(rows),
        "ok": sum(1 for r in rows if r["status"] == "ok"),
        "warn": sum(1 for r in rows if r["status"] == "warn"),
        "critical": sum(1 for r in rows if r["status"] == "critical"),
        "hot_critical": sum(1 for r in rows if r["path"] == "hot" and r["status"] == "critical"),
    }
    group_counts: dict[str, dict[str, int]] = {}
    for row in rows:
        group = str(row.get("group") or "unknown")
        bucket = group_counts.setdefault(group, {"total": 0, "ok": 0, "warn": 0, "critical": 0})
        bucket["total"] += 1
        bucket[row["status"]] += 1

    flow_counts = {
        "total": len(flows),
        "ok": sum(1 for r in flows if r["status"] == "ok"),
        "warn": sum(1 for r in flows if r["status"] == "warn"),
        "critical": sum(1 for r in flows if r["status"] == "critical"),
        "hot_critical": sum(1 for r in flows if r["path"] == "hot" and r["status"] == "critical"),
    }

    topology = build_orchestration_topology(rows_by_name, flows)

    return {
        "schema_version": "service_registry_snapshot_v1",
        "updated_at": utc_now(),
        "overall": "critical" if counts["critical"] or flow_counts["critical"] else "warn" if counts["warn"] or flow_counts["warn"] else "ok",
        "summary": counts,
        "flow_summary": flow_counts,
        "groups": group_counts,
        "topology": topology,
        "rows": rows,
        "flows": flows,
        "notes": "Read-only registry over existing systemd units. It does not restart or modify services.",
    }


def main() -> int:
    payload = build_snapshot()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(OUT.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(OUT)
    print(json.dumps({"overall": payload["overall"], **payload["summary"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

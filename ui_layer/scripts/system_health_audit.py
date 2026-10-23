#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/srv/ai-server/trading")
OUT = ROOT / "ui_layer/runtime/system_health_report.json"
V4_SETTINGS = ROOT / "execution_layer_v4/config/settings.json"
V4_DECISION_FLOW = ROOT / "execution_layer_v4/runtime/decision_flow_snapshot.json"
SERVICE_REGISTRY_SCRIPT = ROOT / "maintenance/scripts/build_service_registry_snapshot.py"
SERVICE_REGISTRY_OUT = ROOT / "ui_layer/runtime/service_registry_snapshot.json"

SYSTEM_UNITS = [
    ("collector", "crypto-ws-collector.service", "critical"),
    ("shadow_dashboard", "signal-shadow-dashboard.service", "critical"),
    ("shadow_tracker", "signal-shadow-tracker.service", "critical"),
    ("signal_cycle", "signal-layer-cycle.timer", "critical"),
    ("research_cycle", "trading-research-cycle.timer", "normal"),
    ("research_daily", "trading-research-daily-pipeline.timer", "normal"),
    ("collector_watchdog", "ws-collector-watchdog.timer", "critical"),
]

USER_UNITS = [
    ("hub_ui", "trading-ui-layer.service", "critical"),
    ("v4_ui", "execution-layer-v4-ui.service", "critical"),
    ("v4_strategy_ready", "execution-layer-v4-strategy-ready.path", "critical"),
    ("v4_manage", "execution-layer-v4-manage.timer", "critical"),
    ("v4_sync", "execution-layer-v4-sync.timer", "critical"),
    ("shadow_v4_trace", "shadow-v4-trace.timer", "normal"),
    ("v4_research_light", "v4-research-room-light.timer", "normal"),
    ("v4_research_data", "v4-research-room-data.timer", "normal"),
]

OPTIONAL_SYSTEM_UNITS = [
    ("chronos_consensus", "chronos-consensus.service"),
    ("comfyui", "comfyui.service"),
    ("gpu_idle_trim", "gpu-idle-trim.service"),
]

WATCH_FILES = [
    ("strategy_v4_queue", ROOT / "execution_layer_v4/runtime/strategy_v4_queue.json", 2 * 60, "critical"),
    # V4 manage runs frequently, but Binance demo conditional endpoints can stretch a
    # cycle past one minute. Treat 3 minutes as the first real stale boundary.
    ("v4_lifecycle", ROOT / "execution_layer_v4/runtime/lifecycle_reconcile.json", 180, "critical"),
    ("v4_profit_lock", ROOT / "execution_layer_v4/runtime/profit_lock_mirror.json", 180, "critical"),
    ("v4_telemetry", ROOT / "execution_layer_v4/runtime/telemetry_audit.json", 180, "normal"),
    ("research_overlay", ROOT / "research_lab/reports/research_ui_overlay.json", 9 * 60 * 60, "normal"),
    ("sentiment", ROOT / "research_lab/reports/market_sentiment_advice.json", 9 * 60 * 60, "normal"),
]

ENDPOINTS = [
    ("collector_status", "http://127.0.0.1:8000/ws-collector/status", "critical"),
    ("collector_freshness", "http://127.0.0.1:8000/ws-collector/freshness", "normal"),
    ("shadow_ui", "http://127.0.0.1:8721/main_summary.json", "critical"),
    ("hub_ui", "http://127.0.0.1:8740/api/health", "critical"),
    ("v4_ui", "http://127.0.0.1:8094/", "critical"),
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def run(cmd: list[str], timeout: float = 5.0) -> dict[str, Any]:
    try:
        p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        return {"ok": p.returncode == 0, "returncode": p.returncode, "stdout": p.stdout, "stderr": p.stderr}
    except Exception as exc:
        return {"ok": False, "returncode": -1, "stdout": "", "stderr": str(exc)}


def systemctl_show(unit: str, user: bool = False) -> dict[str, Any]:
    cmd = ["systemctl"]
    if user:
        cmd.append("--user")
    cmd += [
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
        "ActiveEnterTimestamp",
        "-p",
        "InactiveEnterTimestamp",
    ]
    env = os.environ.copy()
    if user:
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    try:
        p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5, env=env)
    except Exception as exc:
        return {"ok": False, "unit": unit, "error": str(exc)}
    data: dict[str, Any] = {"ok": p.returncode == 0, "unit": unit}
    for line in p.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            data[k] = v
    if p.returncode != 0:
        data["error"] = p.stderr.strip() or p.stdout.strip()
    return data


def unit_ok(row: dict[str, Any]) -> bool:
    return row.get("ActiveState") == "active" and row.get("SubState") not in {"failed", "auto-restart"}


def optional_unit_ok(row: dict[str, Any]) -> bool:
    if unit_ok(row):
        return True
    return (
        row.get("ActiveState") == "inactive"
        and row.get("SubState") == "dead"
        and row.get("Result") == "success"
        and str(row.get("ExecMainStatus") or "0") == "0"
    )


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def read_json_safe(path: Path, default: Any) -> Any:
    try:
        return read_json(path)
    except Exception:
        return default


def v4_maintenance_mode(settings: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("demo_degraded_mode_candidate") if isinstance(settings.get("demo_degraded_mode_candidate"), dict) else {}
    blocked_reason = cfg.get("blocked_reason")
    maintenance = bool(
        settings.get("order_submit_enabled") is False
        and cfg.get("blocked_for_now") is True
        and blocked_reason
    )
    return {
        "enabled": maintenance,
        "order_submit_enabled": settings.get("order_submit_enabled"),
        "blocked_for_now": cfg.get("blocked_for_now"),
        "blocked_reason": blocked_reason,
    }


def file_status(name: str, path: Path, max_age: int, severity: str) -> dict[str, Any]:
    exists = path.exists()
    mtime = path.stat().st_mtime if exists else None
    age = (time.time() - mtime) if mtime else None
    status = "ok" if exists and age is not None and age <= max_age else "bad"
    return {
        "name": name,
        "path": str(path),
        "exists": exists,
        "mtime": datetime.fromtimestamp(mtime, timezone.utc).isoformat() if mtime else None,
        "age_seconds": round(age, 2) if age is not None else None,
        "max_age_seconds": max_age,
        "status": status,
        "severity": severity,
    }


def fetch_endpoint(name: str, url: str, severity: str) -> dict[str, Any]:
    started = time.time()
    row: dict[str, Any] = {"name": name, "url": url, "severity": severity}
    raw = b""
    last_error: Exception | None = None
    for attempt in range(1, 4):
        try:
            with urllib.request.urlopen(url, timeout=6) as res:
                raw = res.read(700000)
                row["http_status"] = res.status
            row["attempts"] = attempt
            break
        except Exception as exc:
            last_error = exc
            if attempt < 3:
                time.sleep(0.2 * attempt)
    else:
        row.update({
            "status": "bad",
            "error": str(last_error),
            "attempts": 3,
            "latency_ms": round((time.time() - started) * 1000, 2),
        })
        return row
    row["latency_ms"] = round((time.time() - started) * 1000, 2)
    row["status"] = "ok" if int(row.get("http_status") or 0) < 400 else "bad"
    try:
        payload = json.loads(raw)
    except Exception:
        payload = None
    if name == "collector_status" and isinstance(payload, dict):
        s = payload.get("status") or payload
        row["connected"] = bool(s.get("connected"))
        row["quote_connected"] = bool(s.get("quote_connected"))
        row["last_message_age_seconds"] = s.get("last_message_age_seconds")
        if not row["connected"] or (row["last_message_age_seconds"] is not None and row["last_message_age_seconds"] > 15):
            row["status"] = "bad"
    if name == "collector_freshness" and isinstance(payload, dict):
        rows = (payload.get("freshness") or {}).get("rows") or []
        stale = [r for r in rows if r.get("stale")]
        stale_5m = [r for r in stale if r.get("timeframe") == "5m"]
        row["rows"] = len(rows)
        row["stale_count"] = len(stale)
        row["stale_5m_count"] = len(stale_5m)
        if len(stale_5m) > 20:
            row["status"] = "warn"
    return row


def refresh_service_registry_snapshot() -> dict[str, Any]:
    if SERVICE_REGISTRY_SCRIPT.exists():
        run(["python3", str(SERVICE_REGISTRY_SCRIPT)], timeout=12)
    payload = read_json_safe(SERVICE_REGISTRY_OUT, {})
    if not isinstance(payload, dict):
        return {}
    return payload


def decision_flow_issue() -> dict[str, Any] | None:
    payload = read_json_safe(V4_DECISION_FLOW, {})
    if not isinstance(payload, dict):
        return None
    status = str(payload.get("status") or "").lower()
    if status not in {"critical", "bad"}:
        return None
    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    blockers = payload.get("top_blockers") if isinstance(payload.get("top_blockers"), list) else []
    top = blockers[0] if blockers and isinstance(blockers[0], dict) else {}
    reason = top.get("reason") or "decision_flow_critical"
    return {
        "severity": "critical",
        "kind": "flow",
        "name": "v4_decision_flow",
        "message": (
            f"status={status}; reason={reason}; "
            f"candidates={summary.get('candidate_count')}; "
            f"submitted={summary.get('submitted_count')}; "
            f"pipeline_fault={summary.get('pipeline_fault_count')}"
        ),
        "failure_class": "decision_flow_fault",
        "recovery_mode": "inspect_v4_decision_flow",
        "runbook_hint": "Open Karar Akisi / Sessizlik Teshisi and inspect top blockers.",
    }


def main() -> None:
    issues: list[dict[str, Any]] = []
    v4_settings = read_json_safe(V4_SETTINGS, {})
    v4_maintenance = v4_maintenance_mode(v4_settings)

    services = []
    for name, unit, severity in SYSTEM_UNITS:
        row = systemctl_show(unit, user=False)
        row.update({"name": name, "scope": "system", "severity": severity, "status": "ok" if unit_ok(row) else "bad"})
        services.append(row)
        if row["status"] != "ok":
            issues.append({"severity": severity, "kind": "unit", "name": name, "message": f"{unit} {row.get('ActiveState')}/{row.get('SubState')}"})

    user_units = []
    for name, unit, severity in USER_UNITS:
        row = systemctl_show(unit, user=True)
        row_status = "ok" if unit_ok(row) else "bad"
        row_severity = severity
        row_note = None

        if name == "v4_strategy_ready" and row_status != "ok" and v4_maintenance.get("enabled"):
            row_status = "maintenance"
            row_severity = "normal"
            row_note = f"maintenance_paused_by_config: {v4_maintenance.get('blocked_reason')}"

        row.update({
            "name": name,
            "scope": "user",
            "severity": row_severity,
            "status": row_status,
            "maintenance": row_note,
        })
        user_units.append(row)

        if row["status"] == "maintenance":
            issues.append({
                "severity": "normal",
                "kind": "unit",
                "name": name,
                "message": row_note or f"{unit} maintenance",
            })
        elif row["status"] != "ok":
            issues.append({"severity": row_severity, "kind": "unit", "name": name, "message": f"{unit} {row.get('ActiveState')}/{row.get('SubState')}"})

    optional_units = []
    for name, unit in OPTIONAL_SYSTEM_UNITS:
        row = systemctl_show(unit, user=False)
        row.update({"name": name, "scope": "system", "severity": "optional", "status": "ok" if optional_unit_ok(row) else "warn"})
        optional_units.append(row)
        if row["status"] != "ok":
            issues.append({"severity": "optional", "kind": "unit", "name": name, "message": f"{unit} {row.get('ActiveState')}/{row.get('SubState')}"})

    files = [file_status(*item) for item in WATCH_FILES]
    for row in files:
        if row["status"] != "ok":
            issues.append({"severity": row["severity"], "kind": "file", "name": row["name"], "message": f"stale or missing age={row.get('age_seconds')}"})

    endpoints = [fetch_endpoint(*item) for item in ENDPOINTS]
    for row in endpoints:
        if row["status"] == "bad":
            issues.append({"severity": row["severity"], "kind": "endpoint", "name": row["name"], "message": row.get("error") or f"status={row.get('http_status')}"})
        elif row["status"] == "warn":
            issues.append({"severity": "normal", "kind": "endpoint", "name": row["name"], "message": f"warning: stale_5m={row.get('stale_5m_count')}"})

    flow_issue = decision_flow_issue()
    if flow_issue:
        issues.append(flow_issue)

    service_registry = refresh_service_registry_snapshot()
    for row in service_registry.get("rows", []) if isinstance(service_registry.get("rows"), list) else []:
        if not isinstance(row, dict) or row.get("status") == "ok":
            continue
        severity = "critical" if row.get("status") == "critical" else "normal"
        issues.append({
            "severity": severity,
            "kind": "orchestration",
            "name": row.get("name"),
            "message": ";".join(str(x) for x in (row.get("issues") or [])) or f"status={row.get('status')}",
            "failure_class": row.get("failure_class"),
            "recovery_mode": row.get("recovery_mode"),
            "runbook_hint": row.get("runbook_hint"),
        })
    for row in service_registry.get("flows", []) if isinstance(service_registry.get("flows"), list) else []:
        if not isinstance(row, dict) or row.get("status") == "ok":
            continue
        severity = "critical" if row.get("status") == "critical" else "normal"
        issues.append({
            "severity": severity,
            "kind": "flow",
            "name": row.get("name"),
            "message": f"{row.get('root_cause')}: {row.get('fix_hint')}",
            "failure_class": row.get("failure_class"),
            "recovery_mode": row.get("recovery_mode"),
            "runbook_hint": row.get("runbook_hint"),
        })

    critical_issues = [i for i in issues if i.get("severity") == "critical"]
    normal_issues = [i for i in issues if i.get("severity") == "normal"]
    optional_issues = [i for i in issues if i.get("severity") == "optional"]
    overall = "bad" if critical_issues else "warn" if normal_issues or optional_issues else "ok"

    payload = {
        "ok": overall == "ok",
        "overall": overall,
        "updated_at": now_iso(),
        "summary": {
            "critical_issues": len(critical_issues),
            "normal_issues": len(normal_issues),
            "optional_issues": len(optional_issues),
            "services_ok": sum(1 for r in services + user_units if r["status"] == "ok"),
            "services_total": len(services) + len(user_units),
            "files_ok": sum(1 for r in files if r["status"] == "ok"),
            "files_total": len(files),
            "endpoints_ok": sum(1 for r in endpoints if r["status"] == "ok"),
            "endpoints_total": len(endpoints),
        },
        "issues": issues[:80],
        "v4_maintenance": v4_maintenance,
        "service_registry": {
            "overall": service_registry.get("overall"),
            "updated_at": service_registry.get("updated_at"),
            "summary": service_registry.get("summary", {}),
            "flow_summary": service_registry.get("flow_summary", {}),
            "groups": service_registry.get("groups", {}),
            "topology": service_registry.get("topology", {}),
            "activity_rows": [
                row for row in (service_registry.get("rows") or [])
                if isinstance(row, dict) and isinstance(row.get("activity"), dict)
            ][:20],
            "problem_rows": [
                row for row in (service_registry.get("rows") or [])
                if isinstance(row, dict) and row.get("status") != "ok"
            ][:20],
            "problem_flows": [
                row for row in (service_registry.get("flows") or [])
                if isinstance(row, dict) and row.get("status") != "ok"
            ][:20],
            "flows": [
                row for row in (service_registry.get("flows") or [])
                if isinstance(row, dict)
            ][:20],
        },
        "services": services,
        "user_services": user_units,
        "optional_services": optional_units,
        "files": files,
        "endpoints": endpoints,
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(OUT)
    print(json.dumps({"overall": overall, **payload["summary"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

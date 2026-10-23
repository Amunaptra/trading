#!/usr/bin/env python3
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def pick(payload: Any, keys: list[str]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    return {key: payload.get(key) for key in keys if key in payload}


def read_optional(settings: dict[str, Any], key: str) -> tuple[dict[str, Any], str | None]:
    path = settings.get(key)
    if not path:
        return {}, None
    return read_json(Path(path), {}), str(path)


def successor_health(activation, consumer, lifecycle, *, now_ms):
    """Read-only current-owner health, not strategy profitability/entry authority."""
    gaps=[]
    if activation.get('environment')!='binance_futures_demo':gaps.append('successor_environment_mismatch')
    if consumer.get('execution_authority')!='V4_DEMO_SUCCESSOR_V2':gaps.append('successor_owner_missing_or_mismatch')
    stamp=consumer.get('generated_at_ms')
    if not isinstance(stamp,(int,float)) or not 0<=now_ms-stamp<=15000:
        gaps.append('successor_consumer_missing_stale_or_future')
    if consumer.get('state')!='ACTIVE_DEMO':gaps.append('successor_not_active_demo')
    if consumer.get('orders_enabled') is not True or activation.get('orders_enabled') is not True:
        gaps.append('successor_entry_disabled')
    try:
        updated=datetime.fromisoformat(str(lifecycle['updated_at']).replace('Z','+00:00'))
        age=now_ms/1000-updated.timestamp()
    except (KeyError,ValueError,TypeError):age=None
    if age is None or not 0<=age<=120:gaps.append('lifecycle_missing_stale_or_future')
    if lifecycle.get('state_write_skipped'):gaps.append('lifecycle_state_write_skipped')
    exchange=lifecycle.get('exchange_status') or {}
    for name in ('position_risk','open_orders','open_algo_orders'):
        if (exchange.get(name) or {}).get('ok') is not True:gaps.append('lifecycle_read_unverified:'+name)
    if any(r.get('position_open') and r.get('state')!='PROTECTED_OPEN' for r in lifecycle.get('positions') or []):
        gaps.append('open_position_without_verified_full_protection')
    return dict(pipeline='successor_entry_v2',healthy=not gaps,gaps=gaps,lifecycle_age_seconds=age,
        consumer_age_limit_seconds=15,lifecycle_age_limit_seconds=120,
        candidate_presence_required=False,execution_authority_granted=False,
        economic_validation=False)


def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    reports = Path(settings.get("reports_dir") or ROOT / "reports")
    cfg = settings.get("telemetry_audit") or {}

    raw = read_json(runtime / "raw_signals_snapshot.json", {})
    decision = read_json(runtime / "decision_report.json", {})
    policy = read_json(runtime / "policy_plans.json", {})
    sanitized = read_json(runtime / "sanitized_plans.json", {})
    lifecycle = read_json(runtime / "lifecycle_reconcile.json", {})
    profit = read_json(runtime / "profit_lock_mirror.json", {})
    submit = read_json(runtime / "entry_submit_result.json", {})
    protect = read_json(runtime / "protect_position_result.json", {})
    research_overlay = read_json(runtime / "research_overlay.json", {})

    signal_health, signal_health_path = read_optional(settings, "signal_health_audit_path")
    signal_sync, signal_sync_path = read_optional(settings, "signal_sync_audit_path")
    signal_perf, signal_perf_path = read_optional(settings, "signal_performance_report_path")
    research_ui, research_ui_path = read_optional(settings, "research_ui_overlay_path")

    source_count = int(raw.get("count") or 0) if isinstance(raw, dict) else 0
    candidate_count = len(decision.get("execution_candidates") or []) if isinstance(decision, dict) else 0
    rejected_count = len(decision.get("execution_rejections") or []) if isinstance(decision, dict) else 0
    protected_count = 0
    unprotected_count = 0
    stale_read_guard_count = 0
    for row in lifecycle.get("positions") or []:
        state = str(row.get("state") or "")
        if row.get("stale_exchange_read") or isinstance(row.get("read_health"), dict):
            stale_read_guard_count += 1
        if state == "PROTECTED_OPEN":
            protected_count += 1
        elif row.get("position_open") and state in {"OPEN_UNPROTECTED", "EMERGENCY_STOP_ONLY"}:
            unprotected_count += 1

    gaps: list[str] = []
    if source_count <= 0:
        gaps.append("no_raw_ready_signals_seen")
    if not isinstance(signal_health, dict) or not signal_health:
        gaps.append("signal_health_audit_missing_or_unreadable")
    if not isinstance(signal_sync, dict) or not signal_sync:
        gaps.append("signal_sync_audit_missing_or_unreadable")
    if not isinstance(research_ui, dict) or not research_ui:
        gaps.append("research_ui_overlay_missing_or_unreadable")
    if unprotected_count:
        gaps.append("open_position_without_full_protection")
    if settings.get("order_submit_enabled"):
        gaps.append("order_submit_enabled_true")
    if settings.get("apply_stop_update_enabled"):
        gaps.append("apply_stop_update_enabled_true")

    report = {
        "updated_at": utc_now(),
        "version": "execution_v4_telemetry_audit_v1",
        "mode": settings.get("mode"),
        "environment": settings.get("environment"),
        "write_safety": {
            "order_submit_enabled": settings.get("order_submit_enabled"),
            "apply_stop_update_enabled": settings.get("apply_stop_update_enabled"),
            "private_read_enabled": settings.get("private_read_enabled"),
        },
        "sources": {
            "raw_signal_source": pick(raw, ["source_mode", "source_path", "started_at", "updated_at", "count", "engine_names"]),
            "signal_health_audit_path": signal_health_path,
            "signal_sync_audit_path": signal_sync_path,
            "signal_performance_report_path": signal_perf_path,
            "research_ui_overlay_path": research_ui_path,
        },
        "signal_layer_telemetry": {
            "health": pick(signal_health, ["updated_at", "status", "ok", "errors", "warnings"]),
            "sync": pick(signal_sync, ["updated_at", "status", "timer", "cycle", "issues"]),
            "performance": pick(signal_perf, ["updated_at", "closed", "active", "tp1", "tp2", "stop", "be_stop", "winrate", "expectancy"]),
        },
        "research_telemetry": {
            "v4_runtime_overlay": research_overlay.get("summary") if isinstance(research_overlay, dict) else {},
            "research_ui": pick(research_ui, ["updated_at", "status", "summary", "signals", "warnings"]),
        },
        "decision_telemetry": {
            "policy": decision.get("policy") if isinstance(decision, dict) else {},
            "sanitizer": decision.get("sanitizer") if isinstance(decision, dict) else {},
            "pro_scalp_sanitizer": decision.get("pro_scalp_sanitizer") if isinstance(decision, dict) else {},
            "decision": decision.get("decision") if isinstance(decision, dict) else {},
            "candidate_count": candidate_count,
            "rejected_count": rejected_count,
        },
        "execution_telemetry": {
            "submit": pick(submit, ["updated_at", "status", "submitted", "reasons", "intent"]),
            "lifecycle": pick(lifecycle, ["updated_at", "exchange_status", "plan_count", "open_position_count", "tracked_count"]),
            "protected_count": protected_count,
            "unprotected_count": unprotected_count,
            "stale_read_guard_count": stale_read_guard_count,
            "profit_lock": pick(profit, ["updated_at", "input_count", "mirrored_count", "recommended_count"]),
            "protection": pick(protect, ["updated_at", "status", "submitted", "reasons", "symbol", "plan_hash"]),
        },
        "gaps": gaps,
        "complete_enough_for_demo_readiness": not any(g for g in gaps if g in {
            "no_raw_ready_signals_seen",
            "open_position_without_full_protection",
            "order_submit_enabled_true",
            "apply_stop_update_enabled_true",
        }),
    }

    activation=read_json(ROOT/'config/successor_demo_activation_v2.json',{})
    if activation.get('schema_version')=='SuccessorV4DemoActivationV2' and activation.get('execution_authority')=='V4_DEMO_SUCCESSOR_V2':
        consumer=read_json(runtime/'successor_demo_consumer_v2.json',{})
        health=successor_health(activation,consumer,lifecycle,now_ms=datetime.now(timezone.utc).timestamp()*1000)
        report['legacy_pipeline_diagnostics']=dict(gaps=report['gaps'],active=False)
        report['active_pipeline_health']=health
        report['successor_execution']=pick(consumer,['generated_at_ms','state','symbol_count','orders_enabled',
            'latest_result','latest_recovery_result','active_reservations','demo_read_metrics'])
        report['gaps']=health['gaps']
        report['complete_enough_for_demo_readiness']=health['healthy']

    output = Path(cfg.get("output_path") or runtime / "telemetry_audit.json")
    report_path = Path(cfg.get("report_path") or reports / "latest_telemetry_audit.json")
    atomic_write(output, report)
    atomic_write(report_path, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

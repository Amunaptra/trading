#!/usr/bin/env python3
"""Runtime schema-contract audit, warning-only.

Phase 2 migration helper. It reads compact runtime/report files and selected
JSONL tails, then reports missing metadata or row-level required fields. It
never changes trading state and never blocks execution.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/srv/ai-server/trading")
REPORT = ROOT / "maintenance/reports/runtime_schema_contract_audit.json"

JSON_CONTRACTS = [
    {
        "name": "signal_latest_signals",
        "path": ROOT / "signal_layer/runtime/latest_signals.json",
        "allowed_schema_versions": ["signal_latest_signals_v1"],
        "required_top": ["updated_at", "count", "signals"],
        "recommended_top": ["schema_version", "source_layer", "producer", "cycle_id"],
        "rows_key": "signals",
        "required_row": ["symbol", "engine", "timeframe", "side", "state", "entry"],
        "severity": "warn",
    },
    {
        "name": "signal_tradeable_plans",
        "path": ROOT / "signal_layer/runtime/tradeable_plans.json",
        "allowed_schema_versions": ["signal_tradeable_plans_v1"],
        "required_top": ["updated_at", "count", "tradeable_plans"],
        "recommended_top": ["schema_version", "source_layer", "producer", "cycle_id"],
        "rows_key": "tradeable_plans",
        "required_row": ["symbol", "engine", "timeframe", "side", "entry", "stop", "tp1", "tp2"],
        "severity": "warn",
    },
    {
        "name": "signal_engine_status",
        "path": ROOT / "signal_layer/runtime/engine_status.json",
        "allowed_schema_versions": ["signal_engine_status_v1"],
        "required_top": ["updated_at", "started_at", "decisions_count", "signals_count"],
        "recommended_top": ["schema_version", "source_layer", "producer", "cycle_id"],
        "severity": "warn",
    },
    {
        "name": "execution_v4_positions_state",
        "path": ROOT / "execution_layer_v4/runtime/positions_state.json",
        "allowed_schema_versions": ["execution_v4_positions_state_v1"],
        "required_top": ["updated_at", "positions"],
        "recommended_top": ["schema_version", "source_layer", "producer", "open_position_count"],
        "rows_key": "positions",
        "required_row": ["symbol", "state", "position_open"],
        "severity": "warn",
    },
    {
        "name": "execution_v4_decision_report",
        "path": ROOT / "execution_layer_v4/reports/latest_decision_report.json",
        "allowed_schema_versions": ["execution_v4_decision_report_v1"],
        "required_top": ["schema_version", "updated_at", "source_layer", "producer", "version", "schema_contract"],
        "recommended_top": ["generated_at"],
        "severity": "warn",
        "legacy_missing_required_top_keys": ["schema_version", "source_layer", "producer", "schema_contract"],
        "legacy_missing_required_top_severity": "warn",
    },
    {
        "name": "execution_v4_execution_candidates",
        "path": ROOT / "execution_layer_v4/runtime/execution_candidates.json",
        "allowed_schema_versions": ["execution_v4_execution_candidates_v1"],
        "required_top": ["schema_version", "updated_at", "source_layer", "producer", "candidates", "rejected"],
        "recommended_top": ["generated_at"],
        "rows_key": "candidates",
        "required_row": ["symbol", "engine", "timeframe", "side", "state"],
        "severity": "warn",
        "legacy_missing_required_top_keys": ["schema_version", "source_layer", "producer"],
        "legacy_missing_required_top_severity": "warn",
    },
    {
        "name": "execution_v4_sanitized_plans",
        "path": ROOT / "execution_layer_v4/runtime/sanitized_plans.json",
        "allowed_schema_versions": ["execution_v4_sanitized_plans_v1"],
        "required_top": ["schema_version", "updated_at", "source_layer", "producer", "tradeable_plans"],
        "recommended_top": ["generated_at"],
        "rows_key": "tradeable_plans",
        "required_row": ["symbol", "engine", "timeframe", "side", "entry", "stop", "tp1", "tp2"],
        "severity": "warn",
        "legacy_missing_required_top_keys": ["schema_version", "source_layer", "producer"],
        "legacy_missing_required_top_severity": "warn",
    },
    {
        "name": "execution_policy_advice",
        "path": ROOT / "research_lab/reports/execution_policy_advice.json",
        "allowed_schema_versions": ["execution_policy_advice_v1", "execution_policy_advice_v2"],
        "required_top": ["updated_at", "version", "summary"],
        "recommended_top": ["schema_version", "source_layer", "producer", "valid_until"],
        "severity": "warn",
    },
    {
        "name": "market_sentiment_advice",
        "path": ROOT / "research_lab/reports/market_sentiment_advice.json",
        "allowed_schema_versions": ["market_sentiment_advice_v1"],
        "required_top": ["updated_at", "version", "decision"],
        "recommended_top": ["schema_version", "source_layer", "producer", "valid_until"],
        "severity": "warn",
    },
]

JSONL_CONTRACTS = [
    {
        "name": "execution_v4_closed_trades",
        "path": ROOT / "execution_layer_v4/runtime/closed_trades.jsonl",
        "allowed_schema_versions": ["execution_v4_closed_trade_v1"],
        "required_row": ["id", "symbol", "engine", "timeframe", "side", "outcome", "closed_at", "entry_price", "last_price"],
        "recommended_row": ["schema_version", "event_type", "source_layer", "producer"],
        "tail_limit": 500,
        "severity": "warn",
    },
    {
        "name": "execution_v4_order_intents",
        "path": ROOT / "execution_layer_v4/runtime/order_intents.jsonl",
        "allowed_schema_versions": ["execution_v4_order_intent_v1"],
        "required_row": ["symbol", "engine", "timeframe", "side", "plan_hash"],
        "recommended_row": ["schema_version", "event_type", "source_layer", "producer", "event_id"],
        "tail_limit": 500,
        "severity": "warn",
    },
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        return {"_read_error": str(exc)}


def read_jsonl_tail(path: Path, limit: int) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8-sig", errors="replace") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if isinstance(obj, dict):
                rows.append(obj)
    return rows[-limit:]


def missing_keys(obj: dict[str, Any], keys: list[str]) -> list[str]:
    return [k for k in keys if obj.get(k) in (None, "")]


def required_top_key_severity(contract: dict[str, Any], key: str) -> tuple[str, str | None]:
    legacy_keys = set(contract.get("legacy_missing_required_top_keys") or [])
    if key in legacy_keys:
        return contract.get("legacy_missing_required_top_severity", contract.get("severity", "warn")), "legacy_allowed"
    return "critical", None


def audit_json(contract: dict[str, Any]) -> dict[str, Any]:
    path = contract["path"]
    payload = read_json(path)
    issues = []
    if not path.exists():
        return {"name": contract["name"], "path": str(path), "ok": False, "issues": [{"severity": "critical", "reason": "missing_file"}]}
    if not isinstance(payload, dict) or payload.get("_read_error"):
        return {
            "name": contract["name"],
            "path": str(path),
            "ok": False,
            "issues": [{"severity": "critical", "reason": "json_read_error", "detail": payload.get("_read_error") if isinstance(payload, dict) else None}],
        }
    schema_version = payload.get("schema_version")
    if not schema_version:
        issues.append({"severity": contract.get("severity", "warn"), "reason": "missing_schema_version", "mode": "legacy_allowed"})
    elif schema_version not in contract.get("allowed_schema_versions", []):
        issues.append({
            "severity": contract.get("severity", "warn"),
            "reason": "unsupported_schema_version",
            "schema_version": schema_version,
            "allowed": contract.get("allowed_schema_versions", []),
        })
    for key in missing_keys(payload, contract.get("required_top", [])):
        severity, mode = required_top_key_severity(contract, key)
        issue = {"severity": severity, "reason": "missing_required_top_key", "key": key}
        if mode:
            issue["mode"] = mode
        issues.append(issue)
    for key in missing_keys(payload, contract.get("recommended_top", [])):
        if key == "schema_version" and not schema_version:
            continue
        issues.append({"severity": contract.get("severity", "warn"), "reason": "missing_recommended_top_key", "key": key, "mode": "legacy_allowed"})
    rows_key = contract.get("rows_key")
    row_count = None
    checked_rows = 0
    bad_rows = 0
    if rows_key:
        rows = payload.get(rows_key) or []
        row_count = len(rows) if isinstance(rows, list) else None
        for i, row in enumerate(rows[:200] if isinstance(rows, list) else []):
            if not isinstance(row, dict):
                bad_rows += 1
                continue
            missing = missing_keys(row, contract.get("required_row", []))
            if missing:
                bad_rows += 1
                if bad_rows <= 10:
                    issues.append({"severity": "critical", "reason": "row_missing_required_keys", "row_index": i, "missing": missing})
            checked_rows += 1
    return {
        "name": contract["name"],
        "path": str(path),
        "ok": not any(i["severity"] == "critical" for i in issues),
        "schema_version": schema_version,
        "updated_at": payload.get("updated_at"),
        "row_count": row_count,
        "checked_rows": checked_rows,
        "bad_rows": bad_rows,
        "issues": issues,
    }


def audit_jsonl(contract: dict[str, Any]) -> dict[str, Any]:
    path = contract["path"]
    issues = []
    if not path.exists():
        return {"name": contract["name"], "path": str(path), "ok": False, "issues": [{"severity": "critical", "reason": "missing_file"}]}
    rows = read_jsonl_tail(path, int(contract.get("tail_limit") or 500))
    missing_schema = 0
    unsupported_schema = 0
    bad_rows = 0
    for i, row in enumerate(rows):
        schema_version = row.get("schema_version")
        if not schema_version:
            missing_schema += 1
        elif schema_version not in contract.get("allowed_schema_versions", []):
            unsupported_schema += 1
        missing = missing_keys(row, contract.get("required_row", []))
        if missing:
            bad_rows += 1
            if bad_rows <= 10:
                issues.append({"severity": "critical", "reason": "row_missing_required_keys", "tail_row_index": i, "missing": missing})
    if missing_schema:
        issues.append({"severity": contract.get("severity", "warn"), "reason": "rows_missing_schema_version", "count": missing_schema, "mode": "legacy_allowed"})
    if unsupported_schema:
        issues.append({"severity": contract.get("severity", "warn"), "reason": "rows_unsupported_schema_version", "count": unsupported_schema})
    return {"name": contract["name"], "path": str(path), "ok": bad_rows == 0, "checked_rows": len(rows), "bad_rows": bad_rows, "issues": issues}


def main() -> int:
    results = [audit_json(c) for c in JSON_CONTRACTS] + [audit_jsonl(c) for c in JSONL_CONTRACTS]
    critical = sum(1 for r in results for i in r.get("issues", []) if i.get("severity") == "critical")
    warnings = sum(1 for r in results for i in r.get("issues", []) if i.get("severity") == "warn")
    report = {
        "schema_version": "runtime_schema_contract_audit_v1",
        "updated_at": utc_now(),
        "source_layer": "maintenance",
        "producer": "maintenance/scripts/runtime_schema_contract_audit.py",
        "mode": "warning_only_phase2",
        "summary": {"files_checked": len(results), "critical_issues": critical, "warnings": warnings, "ok": critical == 0},
        "results": results,
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok" if critical == 0 else "warn", **report["summary"], "report": str(REPORT)}, ensure_ascii=False))
    return 0 if critical == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())

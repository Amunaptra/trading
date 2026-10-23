#!/usr/bin/env python3
from __future__ import annotations

import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/srv/ai-server/trading")
SIGNAL_RUNTIME = ROOT / "signal_layer" / "runtime"
V4_RUNTIME = ROOT / "execution_layer_v4" / "runtime"
ACTIVE_WINDOW_SECONDS = 20 * 60


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def read_jsonl_tail(path: Path, max_lines: int = 1000) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()[-max_lines:]
    except Exception:
        return []
    rows: list[dict[str, Any]] = []
    for line in lines:
        try:
            row = json.loads(line)
        except Exception:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def file_meta(path: Path) -> dict[str, Any]:
    exists = path.exists()
    return {
        "path": str(path),
        "exists": exists,
        "size_bytes": path.stat().st_size if exists else None,
        "age_seconds": max(0.0, time.time() - path.stat().st_mtime) if exists else None,
    }


def parse_dt(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        text = str(value)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def age_from_iso(value: Any) -> float | None:
    dt = parse_dt(value)
    if not dt:
        return None
    return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())


def plan_rows(doc: Any) -> list[dict[str, Any]]:
    if isinstance(doc, list):
        return [x for x in doc if isinstance(x, dict)]
    if isinstance(doc, dict):
        for key in ("plans", "tradeable_plans", "candidates", "events", "dispositions"):
            value = doc.get(key)
            if isinstance(value, list):
                return [x for x in value if isinstance(x, dict)]
    return []


def identity(row: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        str(row.get("symbol") or "").upper(),
        str(row.get("engine") or ""),
        str(row.get("timeframe") or ""),
        str(row.get("side") or "").lower(),
    )


def has_any(row: dict[str, Any], keys: list[str]) -> bool:
    text = json.dumps(row, ensure_ascii=False)
    return any(k in text for k in keys)


def forecast_payload(row: dict[str, Any]) -> dict[str, Any]:
    contract = row.get("chronos_consensus") if isinstance(row.get("chronos_consensus"), dict) else {}
    source_plan = row.get("source_plan") if isinstance(row.get("source_plan"), dict) else {}
    source_signal = source_plan.get("source_signal") if isinstance(source_plan.get("source_signal"), dict) else {}
    src = source_plan or row
    return {
        "forecast_state": contract.get("state") or row.get("forecast_state") or src.get("forecast_state") or source_signal.get("forecast_state"),
        "forecast_direction": contract.get("decision") or contract.get("direction") or row.get("forecast_direction") or src.get("forecast_direction") or source_signal.get("forecast_direction"),
        "forecast_alignment": contract.get("alignment") or row.get("forecast_alignment") or src.get("forecast_alignment") or source_signal.get("forecast_alignment"),
        "forecast_confidence": contract.get("confidence") if contract.get("confidence") is not None else row.get("forecast_confidence", src.get("forecast_confidence", source_signal.get("forecast_confidence"))),
        "forecast_score": contract.get("score") if contract.get("score") is not None else row.get("forecast_score", src.get("forecast_score", source_signal.get("forecast_score"))),
        "forecast_source_updated_at": contract.get("source_updated_at") or row.get("forecast_source_updated_at") or src.get("forecast_source_updated_at") or source_signal.get("forecast_source_updated_at"),
        "forecast_aggressive_direction": row.get("forecast_aggressive_direction") or src.get("forecast_aggressive_direction") or source_signal.get("forecast_aggressive_direction"),
        "forecast_moderate_direction": row.get("forecast_moderate_direction") or src.get("forecast_moderate_direction") or source_signal.get("forecast_moderate_direction"),
        "forecast_conflict": contract.get("conflict") if contract.get("conflict") is not None else row.get("forecast_conflict", src.get("forecast_conflict", source_signal.get("forecast_conflict"))),
    }


def compact(row: dict[str, Any]) -> dict[str, Any]:
    payload = forecast_payload(row)
    has_chronos_text = has_any(row, ["chronos", "consensus"])
    has_forecast_fields = any(v not in (None, "") for v in payload.values())
    return {
        "symbol": row.get("symbol"),
        "engine": row.get("engine"),
        "timeframe": row.get("timeframe"),
        "side": row.get("side"),
        "state": row.get("state"),
        "stage": row.get("stage"),
        "plan_hash": row.get("plan_hash") or row.get("source_plan_hash"),
        "has_chronos_text": has_chronos_text,
        "has_forecast_fields": has_forecast_fields,
        "has_chronos_contract": has_chronos_text or has_forecast_fields,
        "forecast": payload,
    }


def row_age_seconds(row: dict[str, Any]) -> float | None:
    payload = forecast_payload(row)
    for key in (
        payload.get("forecast_source_updated_at"),
        row.get("event_at"),
        row.get("updated_at"),
        row.get("created_at"),
    ):
        age = age_from_iso(key)
        if age is not None:
            return age
    return None


def latest_intents_by_identity() -> dict[tuple[str, str, str, str], dict[str, Any]]:
    out: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for row in read_jsonl_tail(V4_RUNTIME / "order_intents.jsonl", 2000):
        key = identity(row)
        if key[0]:
            out[key] = row
    latest = read_json(V4_RUNTIME / "latest_order_intent.json", {})
    if isinstance(latest, dict):
        key = identity(latest)
        if key[0]:
            out[key] = latest
    return out


def build_audit() -> dict[str, Any]:
    signal_sources = {
        "tradeable_plans": SIGNAL_RUNTIME / "tradeable_plans.json",
        "trade_plans": SIGNAL_RUNTIME / "trade_plans.json",
        "forecast_signals": SIGNAL_RUNTIME / "forecast_signals.json",
        "chronos_forecast_snapshot": SIGNAL_RUNTIME / "chronos_forecast_snapshot.json",
    }
    v4_sources = {
        "execution_candidates": V4_RUNTIME / "execution_candidates.json",
        "latest_decisions": V4_RUNTIME / "latest_execution_decision_events.json",
        "latest_dispositions": V4_RUNTIME / "latest_tradeable_plan_dispositions.json",
        "latest_order_intent": V4_RUNTIME / "latest_order_intent.json",
    }

    signal_rows: dict[str, list[dict[str, Any]]] = {}
    v4_rows: dict[str, list[dict[str, Any]]] = {}
    for name, path in signal_sources.items():
        signal_rows[name] = plan_rows(read_json(path, []))
    for name, path in v4_sources.items():
        v4_rows[name] = plan_rows(read_json(path, {}))

    signal_by_id: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for source_name in ("tradeable_plans", "trade_plans"):
        for row in signal_rows.get(source_name, []):
            key = identity(row)
            if key[0]:
                signal_by_id[key] = row

    candidates = v4_rows.get("execution_candidates", [])
    decisions = v4_rows.get("latest_decisions", [])
    dispositions = v4_rows.get("latest_dispositions", [])
    intents_by_id = latest_intents_by_identity()

    rows: list[dict[str, Any]] = []
    all_keys = []
    for row in candidates + decisions + dispositions:
        key = identity(row)
        if key[0] and key not in all_keys:
            all_keys.append(key)

    for key in all_keys:
        sig = signal_by_id.get(key, {})
        cand = next((r for r in candidates if identity(r) == key), {})
        dec = next((r for r in decisions if identity(r) == key), {})
        disp = next((r for r in dispositions if identity(r) == key), {})
        intent = intents_by_id.get(key, {})
        freshest_age = min(
            [age for age in [row_age_seconds(cand), row_age_seconds(dec), row_age_seconds(disp), row_age_seconds(intent)] if age is not None],
            default=None,
        )
        if not cand and freshest_age is not None and freshest_age > ACTIVE_WINDOW_SECONDS:
            continue
        row = {
            "identity": {
                "symbol": key[0],
                "engine": key[1],
                "timeframe": key[2],
                "side": key[3],
            },
            "signal_tradeable_plan": compact(sig) if sig else None,
            "v4_candidate": compact(cand) if cand else None,
            "v4_decision": compact(dec) if dec else None,
            "v4_disposition": compact(disp) if disp else None,
            "order_intent": compact(intent) if intent else None,
        }
        checks = {
            "signal_has_chronos": bool(sig and has_any(sig, ["chronos", "consensus"])),
            "signal_has_forecast": bool(sig and compact(sig)["has_forecast_fields"]),
            "candidate_has_chronos": bool(cand and has_any(cand, ["chronos", "consensus"])),
            "candidate_has_forecast": bool(cand and compact(cand)["has_forecast_fields"]),
            "candidate_has_contract": bool(cand and compact(cand)["has_chronos_contract"]),
            "decision_has_forecast": bool(dec and compact(dec)["has_forecast_fields"]),
            "intent_has_chronos": bool(intent and has_any(intent, ["chronos", "consensus"])),
            "intent_has_forecast": bool(intent and compact(intent)["has_forecast_fields"]),
            "intent_has_contract": bool(intent and compact(intent)["has_chronos_contract"]),
        }
        issues = []
        if checks["signal_has_chronos"] and not checks["candidate_has_chronos"]:
            issues.append("chronos_dropped_before_v4_candidate")
        if checks["signal_has_forecast"] and not checks["candidate_has_contract"]:
            issues.append("chronos_contract_missing_before_v4_candidate")
        if checks["decision_has_forecast"] and not checks["intent_has_contract"] and intent:
            issues.append("chronos_contract_not_carried_to_order_intent")
        if checks["signal_has_chronos"] and intent and not checks["intent_has_chronos"]:
            issues.append("chronos_not_carried_to_order_intent")
        if not sig:
            issues.append("no_matching_signal_tradeable_plan_for_v4_identity")
        row["checks"] = checks
        row["issues"] = issues
        row["status"] = "ok" if not issues else "contract_gap"
        rows.append(row)

    source_presence = {}
    for group_name, rows_by_source in (("signal", signal_rows), ("v4", v4_rows)):
        for name, rows_ in rows_by_source.items():
            source_presence[f"{group_name}.{name}"] = {
                "row_count": len(rows_),
                "rows_with_chronos": sum(1 for r in rows_ if has_any(r, ["chronos", "consensus"])),
                "rows_with_forecast": sum(1 for r in rows_ if compact(r)["has_forecast_fields"]),
                "rows_with_chronos_contract": sum(1 for r in rows_ if compact(r)["has_chronos_contract"]),
            }

    issue_counts = Counter(issue for row in rows for issue in row["issues"])
    status = "ok"
    if issue_counts:
        critical_issues = {"chronos_dropped_before_v4_candidate"}
        status = "critical" if any(k in critical_issues for k in issue_counts) else "warn"

    return {
        "schema_version": "v4_chronos_contract_audit_v1",
        "updated_at": utc_now(),
        "status": status,
        "summary": {
            "identity_count": len(rows),
            "contract_gap_count": sum(1 for r in rows if r["status"] == "contract_gap"),
            "issue_counts": dict(issue_counts),
            "source_presence": source_presence,
        },
        "rows": rows[:100],
        "files": {name: file_meta(path) for name, path in {**signal_sources, **v4_sources}.items()},
        "note": "Read-only contract audit. It verifies whether Chronos/forecast evidence is carried from signal-layer outputs into V4 candidates, decisions, and order intents.",
    }


def main() -> int:
    audit = build_audit()
    out = V4_RUNTIME / "chronos_contract_audit.json"
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(out)
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

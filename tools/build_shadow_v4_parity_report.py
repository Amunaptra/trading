from __future__ import annotations

import json
import math
import os
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(os.environ.get("TRADING_ROOT", "/srv/ai-server/trading"))
OUT = ROOT / "execution_layer_v4/runtime/shadow_v4_execution_parity_report.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def parse_ts(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value / 1000 if value > 10_000_000_000 else value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def age_seconds(value: Any, now: float) -> float | None:
    ts = parse_ts(value)
    if ts is None:
        return None
    return max(0.0, now - ts)


def num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        x = float(value)
        if math.isnan(x) or math.isinf(x):
            return None
        return x
    except Exception:
        return None


def rows_from_payload(payload: Any, keys: list[str]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in keys:
            value = payload.get(key)
            if isinstance(value, list):
                return [x for x in value if isinstance(x, dict)]
            if isinstance(value, dict):
                return [x for x in value.values() if isinstance(x, dict)]
        for value in payload.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return [x for x in value if isinstance(x, dict)]
    return []


def symbol(row: dict[str, Any]) -> str:
    return str(row.get("symbol") or row.get("coin") or row.get("Symbol") or "").upper()


def side(row: dict[str, Any]) -> str:
    return str(row.get("side") or row.get("Side") or "").lower()


def tf(row: dict[str, Any]) -> str:
    return str(row.get("timeframe") or row.get("tf") or row.get("TF") or "").lower()


def engine(row: dict[str, Any]) -> str:
    return str(row.get("engine") or row.get("Engine") or "")


def plan_hash(row: dict[str, Any]) -> str:
    raw = row.get("plan_hash") or row.get("source_plan_hash") or row.get("signal_hash") or ""
    if not raw and isinstance(row.get("source_plan"), dict):
        raw = row["source_plan"].get("plan_hash") or row["source_plan"].get("source_plan_hash") or ""
    text = str(raw)
    return text.removeprefix("sha256:")


def execution_identity(row: dict[str, Any]) -> str:
    raw = row.get("execution_identity") or ""
    if not raw and isinstance(row.get("source_plan"), dict):
        raw = row["source_plan"].get("execution_identity") or ""
    return str(raw)


def identity(row: dict[str, Any]) -> tuple[str, str, str, str, str]:
    return (symbol(row), side(row), tf(row), engine(row), plan_hash(row))


def loose_key(row: dict[str, Any]) -> tuple[str, str, str, str]:
    return (symbol(row), side(row), tf(row), engine(row))


def source_time(row: dict[str, Any]) -> Any:
    for key in (
        "signal_created_at",
        "source_signal_created_at",
        "created_at",
        "opened_at",
        "open_time",
        "source_candle_open_at",
        "source_candle_open_time",
        "source_candle_close_at",
        "generated_at",
    ):
        if row.get(key):
            return row.get(key)
    src = row.get("source_plan") if isinstance(row.get("source_plan"), dict) else {}
    if src:
        return source_time(src)
    basis = row.get("source_plan_identity_basis") if isinstance(row.get("source_plan_identity_basis"), dict) else {}
    if basis:
        return source_time(basis)
    return None


def source_candle_age(row: dict[str, Any], now: float) -> float | None:
    for key in (
        "source_candle_age_seconds",
        "source_age_seconds",
        "signal_age_seconds",
        "age_seconds",
    ):
        val = num(row.get(key))
        if val is not None:
            return val
    src = row.get("source_plan") if isinstance(row.get("source_plan"), dict) else {}
    if src:
        val = source_candle_age(src, now)
        if val is not None:
            return val
    return age_seconds(source_time(row), now)


def short_reason(row: dict[str, Any]) -> str:
    for key in ("reason", "status", "outcome", "block_reason", "failure_class"):
        if row.get(key):
            return str(row.get(key))
    return "-"


def index_rows(rows: list[dict[str, Any]]) -> tuple[dict[tuple[str, str, str, str, str], dict[str, Any]], dict[tuple[str, str, str, str], list[dict[str, Any]]]]:
    exact: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
    loose: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        if not symbol(row):
            continue
        exact.setdefault(identity(row), row)
        loose.setdefault(loose_key(row), []).append(row)
    return exact, loose


def index_by_execution_identity(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = execution_identity(row)
        if key:
            out.setdefault(key, row)
    return out


def load() -> dict[str, Any]:
    return {
        "shadow_positions": read_json(ROOT / "signal_layer/runtime/shadow_positions.json", {}),
        "shadow_summary": read_json(ROOT / "signal_layer/runtime/shadow_summary.json", {}),
        "tradeable_plans": read_json(ROOT / "signal_layer/runtime/tradeable_plans.json", {}),
        "trade_plans": read_json(ROOT / "signal_layer/runtime/trade_plans.json", {}),
        "shadow_only_plans": read_json(ROOT / "signal_layer/runtime/shadow_only_plans.json", {}),
        "latest_signals": read_json(ROOT / "signal_layer/runtime/latest_signals.json", {}),
        "v4_candidates": read_json(ROOT / "execution_layer_v4/runtime/execution_candidates.json", {}),
        "entry_submit": read_json(ROOT / "execution_layer_v4/runtime/entry_submit_result.json", {}),
        "decision_flow": read_json(ROOT / "execution_layer_v4/runtime/decision_flow_snapshot.json", {}),
        "decision_report": read_json(ROOT / "execution_layer_v4/runtime/decision_report.json", {}),
        "v4_settings": read_json(ROOT / "execution_layer_v4/config/settings.json", {}),
    }


def main() -> int:
    now = time.time()
    data = load()
    shadow_summary_active = rows_from_payload(data.get("shadow_summary", {}), ["active"])
    shadow_position_rows = rows_from_payload(data["shadow_positions"], ["positions", "active_positions", "open_positions", "rows"])
    shadow_rows = shadow_summary_active or shadow_position_rows
    tradeable_rows = rows_from_payload(data["tradeable_plans"], ["plans", "tradeable_plans", "rows"])
    trade_plan_rows = rows_from_payload(data["trade_plans"], ["plans", "tradeable_plans", "rows"])
    shadow_only_rows = rows_from_payload(data["shadow_only_plans"], ["plans", "tradeable_plans", "rows"])
    latest_signal_rows = rows_from_payload(data["latest_signals"], ["signals", "plans", "rows"])
    candidate_rows = rows_from_payload(data["v4_candidates"], ["candidates", "rows"])
    submit_rows = rows_from_payload(data["entry_submit"].get("submissions") if isinstance(data["entry_submit"], dict) else [], [])
    skipped_rows = rows_from_payload(data["entry_submit"].get("skipped") if isinstance(data["entry_submit"], dict) else [], [])

    trade_exact, trade_loose = index_rows(tradeable_rows)

    cand_exact, cand_loose = index_rows(candidate_rows)
    submit_exact, submit_loose = index_rows(submit_rows)
    skip_exact, skip_loose = index_rows(skipped_rows)
    cand_exec = index_by_execution_identity(candidate_rows)
    submit_exec = index_by_execution_identity(submit_rows)
    skip_exec = index_by_execution_identity(skipped_rows)

    active_shadow = [
        row for row in shadow_rows
        if str(row.get("status") or row.get("state") or "").lower() in ("active", "open", "break_even", "protected_open")
        or row.get("closed_at") is None and symbol(row)
    ]

    comparisons: list[dict[str, Any]] = []
    for row in active_shadow:
        ident = identity(row)
        loose = loose_key(row)
        exec_id = execution_identity(row)
        cand = cand_exec.get(exec_id) or cand_exact.get(ident) or (cand_loose.get(loose) or [None])[0]
        sub = submit_exec.get(exec_id) or submit_exact.get(ident) or (submit_loose.get(loose) or [None])[0]
        skip = skip_exec.get(exec_id) or skip_exact.get(ident) or (skip_loose.get(loose) or [None])[0]
        shadow_age = source_candle_age(row, now)
        cand_age = source_candle_age(cand, now) if cand else None
        comparisons.append({
            "symbol": symbol(row),
            "engine": engine(row),
            "timeframe": tf(row),
            "side": side(row),
            "plan_hash": plan_hash(row),
            "execution_identity": exec_id,
            "shadow_status": row.get("status") or row.get("state"),
            "shadow_entry": row.get("entry"),
            "shadow_stop": row.get("stop"),
            "shadow_pnl_pct": row.get("pnl_pct") or row.get("pnl_percent") or row.get("pnl"),
            "shadow_r": row.get("r") or row.get("R") or row.get("r_multiple"),
            "v4_candidate": cand is not None,
            "v4_submitted": bool(sub and sub.get("submitted")),
            "v4_skipped": skip is not None,
            "v4_reason": short_reason(skip or sub or cand or {}),
            "shadow_source_age_seconds": round(shadow_age, 3) if shadow_age is not None else None,
            "v4_candidate_age_seconds": round(cand_age, 3) if cand_age is not None else None,
            "candidate_entry_type": cand.get("entry_type") if cand else None,
            "candidate_quality_score": cand.get("quality_score") if cand else None,
            "candidate_chronos_note": (((cand.get("chronos_consensus") or {}).get("note")) if cand else None),
        })

    reasons: dict[str, int] = {}
    for row in skipped_rows:
        reasons[short_reason(row)] = reasons.get(short_reason(row), 0) + 1

    candidate_ages = [source_candle_age(row, now) for row in candidate_rows]
    candidate_ages = [x for x in candidate_ages if x is not None]

    def loose_set(rows: list[dict[str, Any]]) -> set[tuple[str, str, str, str]]:
        return {loose_key(row) for row in rows if symbol(row)}

    tradeable_set = loose_set(tradeable_rows)
    trade_plan_set = loose_set(trade_plan_rows)
    shadow_only_set = loose_set(shadow_only_rows)
    latest_set = loose_set(latest_signal_rows)
    candidate_set = loose_set(candidate_rows)

    def key_to_text(key: tuple[str, str, str, str]) -> str:
        sym, sd, timeframe, eng = key
        return f"{sym}|{timeframe}|{sd}|{eng}"

    source_alignment = {
        "v4_raw_signal_source": data["v4_settings"].get("raw_signal_source") if isinstance(data["v4_settings"], dict) else None,
        "v4_signal_latest_signals_path": data["v4_settings"].get("signal_latest_signals_path") if isinstance(data["v4_settings"], dict) else None,
        "v4_signal_decisions_jsonl_path": data["v4_settings"].get("signal_decisions_jsonl_path") if isinstance(data["v4_settings"], dict) else None,
        "v4_tradeable_plans_path": data["v4_settings"].get("v3_tradeable_plans_path") if isinstance(data["v4_settings"], dict) else None,
        "tradeable_plan_count": len(tradeable_rows),
        "trade_plan_count": len(trade_plan_rows),
        "shadow_only_plan_count": len(shadow_only_rows),
        "latest_signal_count": len(latest_signal_rows),
        "v4_candidate_count": len(candidate_rows),
        "v4_candidates_in_tradeable_plans": len(candidate_set & tradeable_set),
        "v4_candidates_in_trade_plans": len(candidate_set & trade_plan_set),
        "v4_candidates_in_shadow_only_plans": len(candidate_set & shadow_only_set),
        "v4_candidates_in_latest_signals": len(candidate_set & latest_set),
        "v4_candidates_not_in_tradeable_plans": sorted(key_to_text(k) for k in candidate_set - tradeable_set),
        "tradeable_plans_missing_from_v4_candidates": sorted(key_to_text(k) for k in tradeable_set - candidate_set),
        "v4_candidates_from_shadow_only": sorted(key_to_text(k) for k in candidate_set & shadow_only_set),
    }

    current_cycle: list[dict[str, Any]] = []
    cand_by_loose = {k: v[0] for k, v in cand_loose.items() if v}
    submit_by_loose = {k: v[0] for k, v in submit_loose.items() if v}
    skip_by_loose = {k: v[0] for k, v in skip_loose.items() if v}
    for plan in tradeable_rows:
        key = loose_key(plan)
        cand = cand_by_loose.get(key)
        sub = submit_by_loose.get(key)
        skip = skip_by_loose.get(key)
        age = source_candle_age(plan, now)
        current_cycle.append({
            "symbol": symbol(plan),
            "engine": engine(plan),
            "timeframe": tf(plan),
            "side": side(plan),
            "plan_hash": plan_hash(plan),
            "source_age_seconds": round(age, 3) if age is not None else None,
            "v4_candidate": cand is not None,
            "v4_submitted": bool(sub and sub.get("submitted")),
            "v4_skipped": skip is not None,
            "v4_reason": short_reason(skip or sub or cand or {}),
            "candidate_entry_type": cand.get("entry_type") if cand else None,
            "candidate_drift_pct": cand.get("entry_adverse_drift_pct") if cand else None,
        })

    payload = {
        "schema_version": "shadow_v4_execution_parity_report_v1",
        "generated_at": utc_now(),
        "source_files": {
            "shadow_positions": "signal_layer/runtime/shadow_positions.json",
            "tradeable_plans": "signal_layer/runtime/tradeable_plans.json",
            "v4_candidates": "execution_layer_v4/runtime/execution_candidates.json",
            "entry_submit": "execution_layer_v4/runtime/entry_submit_result.json",
            "decision_flow": "execution_layer_v4/runtime/decision_flow_snapshot.json",
        },
        "summary": {
            "shadow_summary_active_rows": len(shadow_summary_active),
            "shadow_position_dict_rows": len(shadow_position_rows),
            "shadow_position_rows": len(shadow_rows),
            "shadow_active_rows": len(active_shadow),
            "tradeable_plan_rows": len(tradeable_rows),
            "trade_plan_rows": len(trade_plan_rows),
            "shadow_only_plan_rows": len(shadow_only_rows),
            "latest_signal_rows": len(latest_signal_rows),
            "v4_candidate_rows": len(candidate_rows),
            "v4_submission_rows": len(submit_rows),
            "v4_skipped_rows": len(skipped_rows),
            "shadow_active_with_v4_candidate": sum(1 for r in comparisons if r["v4_candidate"]),
            "shadow_active_with_v4_submitted": sum(1 for r in comparisons if r["v4_submitted"]),
            "shadow_active_missing_v4_candidate": sum(1 for r in comparisons if not r["v4_candidate"]),
            "candidate_age_median_seconds": round(statistics.median(candidate_ages), 3) if candidate_ages else None,
            "candidate_age_max_seconds": round(max(candidate_ages), 3) if candidate_ages else None,
            "entry_submit_status": data["entry_submit"].get("status") if isinstance(data["entry_submit"], dict) else None,
            "entry_submitted_count": data["entry_submit"].get("submitted_count") if isinstance(data["entry_submit"], dict) else None,
            "current_tradeable_with_v4_candidate": sum(1 for r in current_cycle if r["v4_candidate"]),
            "current_tradeable_with_v4_submitted": sum(1 for r in current_cycle if r["v4_submitted"]),
            "current_tradeable_missing_v4_candidate": sum(1 for r in current_cycle if not r["v4_candidate"]),
            "decision_flow_summary": data["decision_flow"].get("summary") if isinstance(data["decision_flow"], dict) else None,
        },
        "source_alignment": source_alignment,
        "skip_reasons": dict(sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))),
        "current_cycle": current_cycle,
        "comparisons": sorted(comparisons, key=lambda r: (r["v4_candidate"], r["symbol"])),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "written": str(OUT),
        "summary": payload["summary"],
        "top_skip_reasons": list(payload["skip_reasons"].items())[:10],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

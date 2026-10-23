#!/usr/bin/env python3
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path("/srv/ai-server/trading")
SIGNAL = ROOT / "signal_layer"
REPORT = ROOT / "research_lab" / "reports" / "signal_layer_tradeable_starvation_report.json"
DASHBOARD_REPORT = SIGNAL / "dashboard" / "reports" / "signal_layer_tradeable_starvation_report.json"

CORE_ENGINES = {
    "intraday_long_15m",
    "intraday_short_15m",
    "intraday_long_1h",
    "intraday_short_1h",
    "swing_long_4h",
    "swing_short_4h",
}


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        s = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def rows_from_jsonl(path: Path, cutoff: datetime) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not path.exists():
        return out
    with path.open("r", encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            if not isinstance(row, dict):
                continue
            dt = parse_dt(row.get("source_signal_created_at") or row.get("created_at") or row.get("updated_at"))
            if dt and dt < cutoff:
                continue
            out.append(row)
    return out


def num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def reason_base(row: dict[str, Any]) -> str:
    reason = row.get("policy_block_reason") or row.get("policy_reason")
    if not reason:
        blocks = row.get("policy_blocks")
        if isinstance(blocks, list) and blocks:
            reason = blocks[0]
    if not reason:
        contract = row.get("plan_strength_contract") if isinstance(row.get("plan_strength_contract"), dict) else {}
        if contract.get("reason"):
            reason = contract.get("reason")
    return str(reason or "none").split("|")[0]


def strength_bucket(row: dict[str, Any]) -> str:
    contract = row.get("plan_strength_contract") if isinstance(row.get("plan_strength_contract"), dict) else {}
    proof = str(contract.get("proof") or row.get("strength_proof") or "")
    if proof == "pass" or row.get("tradeable") is True:
        return "strength_pass_or_tradeable_true"

    side = str(row.get("side") or "").lower()
    alignment = str(contract.get("forecast_alignment") or row.get("forecast_alignment") or "").lower()
    direction = str(contract.get("forecast_direction") or row.get("forecast_direction") or "").lower()
    if not (alignment == "aligned" or direction == side):
        return "direction_not_supported"

    required = num(contract.get("required_move_pct") or row.get("required_move_pct"))
    projected = num(contract.get("projected_move_pct") or row.get("projected_move_pct"))
    if required > 0 and projected >= required * 0.85:
        return "near_miss_projected_85pct"
    return "projected_move_too_small"


def compact_row(row: dict[str, Any]) -> dict[str, Any]:
    contract = row.get("plan_strength_contract") if isinstance(row.get("plan_strength_contract"), dict) else {}
    required = num(contract.get("required_move_pct") or row.get("required_move_pct"))
    projected = num(contract.get("projected_move_pct") or row.get("projected_move_pct"))
    return {
        "symbol": row.get("symbol"),
        "engine": row.get("engine"),
        "timeframe": row.get("timeframe"),
        "side": row.get("side"),
        "tradeable": row.get("tradeable"),
        "strength_proof": contract.get("proof") or row.get("strength_proof"),
        "strength_reason": contract.get("reason") or row.get("strength_reason"),
        "required_move_pct": required,
        "projected_move_pct": projected,
        "projected_to_required_ratio": round(projected / required, 6) if required else None,
        "forecast_alignment": contract.get("forecast_alignment") or row.get("forecast_alignment"),
        "forecast_direction": contract.get("forecast_direction") or row.get("forecast_direction"),
        "continuation_score": row.get("continuation_score"),
        "continuation_state": row.get("continuation_state"),
        "entry_timing_label": row.get("entry_timing_label"),
        "timing_quality_score": row.get("timing_quality_score"),
        "htf_1h_trade_alignment": row.get("htf_1h_trade_alignment"),
        "htf_1h_location_zone": row.get("htf_1h_location_zone"),
        "setup_entry_intent": row.get("setup_entry_intent"),
        "reason": reason_base(row),
    }


def analyze_window(hours: int) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=hours)
    rows: list[dict[str, Any]] = []
    rows.extend(rows_from_jsonl(SIGNAL / "data" / "tradeable_plans.jsonl", cutoff))
    rows.extend(rows_from_jsonl(SIGNAL / "data" / "shadow_only_plans.jsonl", cutoff))
    core = [r for r in rows if str(r.get("engine") or "") in CORE_ENGINES]

    by_hour: dict[str, dict[str, int]] = defaultdict(lambda: {"tradeable": 0, "shadow_only": 0})
    for row in core:
        dt = parse_dt(row.get("source_signal_created_at") or row.get("created_at") or row.get("updated_at"))
        hour = dt.strftime("%Y-%m-%dT%H:00:00Z") if dt else "unknown"
        if row.get("tradeable") is True:
            by_hour[hour]["tradeable"] += 1
        else:
            by_hour[hour]["shadow_only"] += 1

    reasons = Counter(reason_base(r) for r in core)
    buckets = Counter(strength_bucket(r) for r in core)
    engine_counts = Counter(f"{r.get('engine')}|{r.get('timeframe')}|{r.get('side')}" for r in core)

    near = [
        compact_row(r)
        for r in core
        if strength_bucket(r) == "near_miss_projected_85pct"
    ]
    near.sort(key=lambda r: r.get("projected_to_required_ratio") or 0, reverse=True)

    return {
        "hours": hours,
        "cutoff": cutoff.isoformat(),
        "core_rows": len(core),
        "tradeable_rows": sum(1 for r in core if r.get("tradeable") is True),
        "shadow_only_rows": sum(1 for r in core if r.get("tradeable") is not True),
        "reason_counts": dict(reasons.most_common()),
        "strength_bucket_counts": dict(buckets.most_common()),
        "engine_counts": dict(engine_counts.most_common()),
        "hourly": dict(sorted(by_hour.items())),
        "near_miss_examples": near[:25],
    }


def main() -> None:
    current_tradeable = read_json(SIGNAL / "runtime" / "tradeable_plans.json", {})
    current_shadow = read_json(SIGNAL / "runtime" / "shadow_only_plans.json", {})
    current_signals = read_json(SIGNAL / "runtime" / "latest_signals.json", {})
    tradeable_rows = current_tradeable.get("tradeable_plans") or current_tradeable.get("plans") or []
    shadow_rows = current_shadow.get("shadow_only_plans") or current_shadow.get("plans") or []
    signal_rows = current_signals.get("signals") or current_signals.get("rows") or []
    current_core_shadow = [r for r in shadow_rows if str(r.get("engine") or "") in CORE_ENGINES]

    report = {
        "schema_version": "signal_layer_tradeable_starvation_report_v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "purpose": "Explain why Signal Layer produced no tradeable plans for main Shadow/V4 mirror path.",
        "runtime": {
            "signals_count": len(signal_rows),
            "tradeable_count": len(tradeable_rows),
            "shadow_only_count": len(shadow_rows),
            "core_shadow_only_count": len(current_core_shadow),
            "tradeable_updated_at": current_tradeable.get("updated_at"),
            "shadow_only_updated_at": current_shadow.get("updated_at"),
        },
        "current_core_shadow_reasons": dict(Counter(reason_base(r) for r in current_core_shadow).most_common()),
        "current_core_strength_buckets": dict(Counter(strength_bucket(r) for r in current_core_shadow).most_common()),
        "current_core_examples": [compact_row(r) for r in current_core_shadow[:25]],
        "windows": {
            "last_6h": analyze_window(6),
            "last_18h": analyze_window(18),
            "last_36h": analyze_window(36),
        },
        "interpretation": {
            "shadow_tracker_contract": "main shadow consumes runtime/tradeable_plans.json only; shadow_only plans must not be fed into main shadow because opened shadow positions can mirror to V4.",
            "safe_next_step": "Do not relax shadow/V4 mirror. Calibrate signal-layer strength/target contract only if near-miss examples also have favorable timing/location evidence.",
        },
    }

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    DASHBOARD_REPORT.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    REPORT.write_text(text, encoding="utf-8")
    DASHBOARD_REPORT.write_text(text, encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "report": str(REPORT),
        "dashboard_report": str(DASHBOARD_REPORT),
        "runtime": report["runtime"],
        "current_core_reasons": report["current_core_shadow_reasons"],
        "last_18h_buckets": report["windows"]["last_18h"]["strength_bucket_counts"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

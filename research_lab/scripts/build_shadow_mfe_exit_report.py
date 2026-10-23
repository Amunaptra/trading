#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any


ROOT = Path(os.environ.get("TRADING_ROOT") or Path(__file__).resolve().parents[2])
SHADOW_POSITIONS = ROOT / "signal_layer/runtime/shadow_positions.json"
REPORTS = ROOT / "research_lab/reports"
OUT = REPORTS / "shadow_mfe_exit_report.json"
DASHBOARD_OUT = ROOT / "signal_layer/dashboard/reports/shadow_mfe_exit_report.json"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def num(value: Any) -> float:
    try:
        return float(value)
    except Exception:
        return 0.0


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def load_shadow_rows() -> list[dict[str, Any]]:
    payload = read_json(SHADOW_POSITIONS, {})
    raw = payload.get("positions") if isinstance(payload, dict) else {}
    if isinstance(raw, dict):
        rows = list(raw.values())
    elif isinstance(raw, list):
        rows = raw
    else:
        rows = []
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "").lower()
        outcome = str(row.get("outcome") or "").lower()
        if status in {"active", "pending_entry", "open"} and not outcome:
            continue
        closed_at = parse_ts(row.get("closed_at") or row.get("updated_at") or row.get("expired_at"))
        if not closed_at:
            continue
        item = dict(row)
        item["_closed_at_dt"] = closed_at
        out.append(item)
    return out


def exit_class(row: dict[str, Any]) -> str:
    outcome = str(row.get("outcome") or "")
    status = str(row.get("status") or "")
    if outcome == "won_profit_lock_stop":
        return "profit_lock"
    if outcome == "won_tp1_be_stop" or status == "stopped_after_tp1":
        return "tp1_be"
    if outcome == "won_tp2" or status == "tp2_hit":
        return "tp2"
    if outcome == "lost" or status == "stopped":
        return "stop"
    if "unfilled" in outcome or status == "expired_entry":
        return "unfilled"
    return outcome or status or "unknown"


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    realized = [num(r.get("realized_pct_est") or r.get("realized_pct_model") or r.get("realized_pct")) for r in rows]
    mfe = [num(r.get("max_favorable_pct")) for r in rows]
    gap = [max(0.0, m - max(0.0, p)) for m, p in zip(mfe, realized)]
    return {
        "count": len(rows),
        "realized_pct_sum": round(sum(realized), 8),
        "realized_pct_avg": round(sum(realized) / len(rows), 8) if rows else 0.0,
        "mfe_pct_avg": round(sum(mfe) / len(rows), 8) if rows else 0.0,
        "mfe_to_realized_gap_avg": round(sum(gap) / len(rows), 8) if rows else 0.0,
        "outcomes": dict(Counter(str(r.get("outcome") or "-") for r in rows)),
    }


def risk_pct(row: dict[str, Any]) -> float:
    value = num(row.get("risk_pct"))
    if value > 0:
        return value
    entry = num(row.get("entry"))
    stop = num(row.get("initial_stop") or row.get("stop"))
    if entry <= 0 or stop <= 0:
        return 0.0
    return abs((entry - stop) / entry * 100.0)


def row_mfe_r(row: dict[str, Any]) -> float:
    value = num(row.get("max_favorable_R"))
    if value > 0:
        return value
    rpct = risk_pct(row)
    if rpct <= 0:
        return 0.0
    return num(row.get("max_favorable_pct")) / rpct


def row_realized_r(row: dict[str, Any]) -> float:
    for key in ("realized_R", "locked_R"):
        value = row.get(key)
        if value not in (None, ""):
            return num(value)
    rpct = risk_pct(row)
    if rpct <= 0:
        return 0.0
    realized = num(row.get("realized_pct_est") or row.get("realized_pct_model") or row.get("realized_pct"))
    return realized / rpct


def timeframe(row: dict[str, Any]) -> str:
    tf = str(row.get("timeframe") or "").lower().strip()
    if tf:
        return tf
    engine = str(row.get("engine") or "").lower()
    if "_4h" in engine:
        return "4h"
    if "_1h" in engine:
        return "1h"
    if "_15m" in engine:
        return "15m"
    if "_5m" in engine:
        return "5m"
    return "-"


def dynamic_profit_lock_profile(row: dict[str, Any]) -> dict[str, Any]:
    """Counterfactual profile only; this report does not change live stops."""
    tf = timeframe(row)
    intent = str(row.get("setup_entry_intent") or "").lower()
    entry_type = str(row.get("entry_type") or "").upper()
    formation = str(row.get("formation") or row.get("continuation_state") or "").lower()
    vol = max(
        num(row.get("volume_ratio")),
        num(row.get("live_volume_ratio")),
        num(row.get("current_bar_volume_ratio")),
        num(row.get("volume")),
    )
    mfe_r = row_mfe_r(row)
    risk = risk_pct(row)

    profile = "balanced"
    trigger_r = 1.50
    lock_r = 0.80

    if tf == "4h":
        profile, trigger_r, lock_r = "runner_wide_4h", 2.20, 1.00
    elif tf == "1h":
        profile, trigger_r, lock_r = "runner_mid_1h", 1.80, 0.90
    elif tf == "15m":
        profile, trigger_r, lock_r = "fast_intraday_15m", 1.35, 0.65

    if "late" in formation or "extension" in formation or "location_risk" in intent:
        profile = f"{profile}_late_or_location_risk"
        trigger_r = max(1.10, trigger_r - 0.25)
        lock_r = max(0.40, lock_r - 0.20)

    if "pullback" in intent or "retest" in intent or entry_type == "LIMIT":
        profile = f"{profile}_pullback"
        trigger_r += 0.20
        lock_r += 0.10

    if vol >= 2.0 and mfe_r >= trigger_r:
        profile = f"{profile}_strong_volume"
        trigger_r += 0.25
        lock_r += 0.15

    if risk >= 3.0:
        profile = f"{profile}_wide_risk"
        trigger_r += 0.25
        lock_r = max(0.35, lock_r - 0.10)

    if lock_r >= trigger_r:
        lock_r = max(0.10, trigger_r * 0.55)

    return {
        "profile": profile,
        "trigger_r": round(trigger_r, 6),
        "lock_r": round(lock_r, 6),
        "timeframe": tf,
        "volatility_proxy_risk_pct": round(risk, 6),
        "volume_proxy": round(vol, 6),
        "mfe_r": round(mfe_r, 6),
        "realized_r": round(row_realized_r(row), 6),
        "would_trigger": bool(mfe_r >= trigger_r),
    }


def dynamic_lock_counterfactual(row: dict[str, Any]) -> dict[str, Any]:
    profile = dynamic_profit_lock_profile(row)
    realized_r = row_realized_r(row)
    lock_r = float(profile["lock_r"])
    outcome = str(row.get("outcome") or row.get("status") or "").lower()
    would_trigger = bool(profile["would_trigger"])
    protected_delta = 0.0
    early_exit_cost = 0.0
    verdict = "no_trigger"

    if would_trigger:
        if realized_r < lock_r and outcome in {"lost", "profit_lock_loss", "stop", "stopped"}:
            verdict = "would_help_protect_loss"
            protected_delta = lock_r - realized_r
        elif realized_r < lock_r:
            verdict = "would_improve_realized_r"
            protected_delta = lock_r - realized_r
        elif realized_r > lock_r and row_mfe_r(row) > realized_r + 0.50:
            verdict = "might_cut_runner_if_too_tight"
            early_exit_cost = realized_r - lock_r
        else:
            verdict = "neutral_or_already_captured"

    return {
        **profile,
        "verdict": verdict,
        "protected_delta_r": round(max(0.0, protected_delta), 6),
        "early_exit_cost_r": round(max(0.0, early_exit_cost), 6),
    }


def summarize_counterfactual(rows: list[dict[str, Any]]) -> dict[str, Any]:
    items = [dynamic_lock_counterfactual(row) for row in rows]
    triggered = [x for x in items if x["would_trigger"]]
    by_verdict = Counter(x["verdict"] for x in items)
    by_profile = Counter(x["profile"] for x in triggered)
    return {
        "count": len(items),
        "triggered_count": len(triggered),
        "triggered_pct": round((len(triggered) / len(items)) * 100.0, 4) if items else 0.0,
        "protected_delta_r_sum": round(sum(x["protected_delta_r"] for x in items), 6),
        "early_exit_cost_r_sum": round(sum(x["early_exit_cost_r"] for x in items), 6),
        "verdicts": dict(sorted(by_verdict.items())),
        "triggered_profiles": dict(sorted(by_profile.items())),
    }


def compact(row: dict[str, Any]) -> dict[str, Any]:
    realized = num(row.get("realized_pct_est") or row.get("realized_pct_model") or row.get("realized_pct"))
    mfe = num(row.get("max_favorable_pct"))
    dynamic_lock = dynamic_lock_counterfactual(row)
    return {
        "symbol": row.get("symbol"),
        "engine": row.get("engine"),
        "timeframe": row.get("timeframe"),
        "side": row.get("side"),
        "status": row.get("status"),
        "outcome": row.get("outcome"),
        "entry_type": row.get("entry_type"),
        "realized_pct": round(realized, 8),
        "max_favorable_pct": round(mfe, 8),
        "mfe_to_realized_gap": round(max(0.0, mfe - max(0.0, realized)), 8),
        "max_favorable_R": row.get("max_favorable_R"),
        "realized_R": row.get("realized_R") or row.get("locked_R"),
        "tp1_pct": row.get("tp1_pct"),
        "tp2_pct": row.get("tp2_pct"),
        "tp2_r": row.get("tp2_r"),
        "target_extension_count": row.get("target_extension_count"),
        "adaptive_profit_lock_possible_early_exit_risk": row.get("adaptive_profit_lock_possible_early_exit_risk"),
        "dynamic_profit_lock_counterfactual": dynamic_lock,
        "closed_at": row.get("closed_at") or row.get("updated_at"),
    }


def main() -> int:
    REPORTS.mkdir(parents=True, exist_ok=True)
    DASHBOARD_OUT.parent.mkdir(parents=True, exist_ok=True)
    now = now_utc()
    rows = load_shadow_rows()
    rows_48h = [r for r in rows if r["_closed_at_dt"] >= now - timedelta(hours=48)]

    # Small realized but high MFE means the idea found movement, but exit/lock
    # harvested too little. Thresholds are percentage points because Shadow
    # stores realized/MFE in percent.
    small_profit_high_mfe = [
        r for r in rows_48h
        if 0.0 < num(r.get("realized_pct_est") or r.get("realized_pct_model") or r.get("realized_pct")) < 0.85
        and num(r.get("max_favorable_pct")) >= 1.50
    ]
    high_gap = sorted(
        rows_48h,
        key=lambda r: num(r.get("max_favorable_pct")) - max(0.0, num(r.get("realized_pct_est") or r.get("realized_pct_model") or r.get("realized_pct"))),
        reverse=True,
    )

    by_engine: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_exit: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows_48h:
        by_engine[str(row.get("engine") or "-")].append(row)
        by_exit[exit_class(row)].append(row)

    report = {
        "schema_version": "shadow_mfe_exit_report_v1",
        "generated_at": now.isoformat(),
        "source": str(SHADOW_POSITIONS),
        "window_hours": 48,
        "summary": summarize(rows_48h),
        "small_profit_high_mfe": {
            "definition": "0 < realized_pct < 0.85 and max_favorable_pct >= 1.50",
            "summary": summarize(small_profit_high_mfe),
            "examples": [compact(r) for r in sorted(small_profit_high_mfe, key=lambda x: num(x.get("max_favorable_pct")), reverse=True)[:30]],
        },
        "by_engine": {k: summarize(v) for k, v in sorted(by_engine.items())},
        "by_exit_class": {k: summarize(v) for k, v in sorted(by_exit.items())},
        "dynamic_profit_lock_counterfactual": {
            "mode": "report_only_no_live_stop_change",
            "summary": summarize_counterfactual(rows_48h),
            "by_engine": {k: summarize_counterfactual(v) for k, v in sorted(by_engine.items())},
            "by_exit_class": {k: summarize_counterfactual(v) for k, v in sorted(by_exit.items())},
            "top_would_help": [
                compact(r) for r in sorted(
                    rows_48h,
                    key=lambda x: dynamic_lock_counterfactual(x).get("protected_delta_r", 0.0),
                    reverse=True,
                )[:30]
                if dynamic_lock_counterfactual(r).get("protected_delta_r", 0.0) > 0
            ],
            "top_might_cut_runner": [
                compact(r) for r in sorted(
                    rows_48h,
                    key=lambda x: dynamic_lock_counterfactual(x).get("early_exit_cost_r", 0.0),
                    reverse=True,
                )[:30]
                if dynamic_lock_counterfactual(r).get("early_exit_cost_r", 0.0) > 0
            ],
        },
        "top_mfe_to_realized_gap": [compact(r) for r in high_gap[:40]],
        "recommended_next_measurement": [
            "If small_profit_high_mfe count remains high after target_extension telemetry, compare target_extension_count>0 rows vs baseline.",
            "Promote adaptive profit lock only after Shadow shows higher realized_pct without larger stop-like losses.",
        ],
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    OUT.write_text(text, encoding="utf-8")
    DASHBOARD_OUT.write_text(text, encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(OUT), "summary": report["summary"], "small_profit_high_mfe": report["small_profit_high_mfe"]["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

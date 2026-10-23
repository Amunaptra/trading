#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any


ROOT = Path(os.environ.get("TRADING_ROOT") or Path(__file__).resolve().parents[2])
RUNTIME = ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime"
PAPER_CLOSED = RUNTIME / "paper_closed_trades.jsonl"
REPORTS = ROOT / "research_lab/reports"
OUT = REPORTS / "llm_profit_lock_counterfactual_report.json"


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
        if value in (None, ""):
            return 0.0
        return float(value)
    except Exception:
        return 0.0


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except FileNotFoundError:
        pass
    return rows


def risk_pct(row: dict[str, Any]) -> float:
    value = num(row.get("risk_pct"))
    if value > 0:
        return value
    entry = num(row.get("entry"))
    stop = num(row.get("initial_stop") or row.get("stop"))
    if entry <= 0 or stop <= 0:
        return 0.0
    return abs((entry - stop) / entry * 100.0)


def mfe_r(row: dict[str, Any]) -> float:
    for key in ("max_favorable_R", "max_favorable_r"):
        value = num(row.get(key))
        if value > 0:
            return value
    rpct = risk_pct(row)
    if rpct <= 0:
        return 0.0
    return num(row.get("max_favorable_pct")) / rpct


def realized_r(row: dict[str, Any]) -> float:
    for key in ("realized_R", "realized_r", "locked_R", "locked_r"):
        if row.get(key) not in (None, ""):
            return num(row.get(key))
    rpct = risk_pct(row)
    if rpct <= 0:
        return 0.0
    realized_pct = num(row.get("realized_pct") or row.get("realized_pct_est") or row.get("realized_pct_model"))
    return realized_pct / rpct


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
    return "-"


def dynamic_profile(row: dict[str, Any]) -> dict[str, Any]:
    tf = timeframe(row)
    entry_style = str(row.get("entry_style") or row.get("entry_type") or "").lower()
    timing = str(row.get("entry_timing_label") or row.get("reason") or "").lower()
    volume = max(num(row.get("volume")), num(row.get("volume_ratio")), num(row.get("current_bar_volume_ratio")))
    risk = risk_pct(row)
    mf = mfe_r(row)

    profile = "balanced"
    trigger_r = 1.50
    lock_r = 0.80
    if tf == "4h":
        profile, trigger_r, lock_r = "llm_runner_wide_4h", 2.20, 1.00
    elif tf == "1h":
        profile, trigger_r, lock_r = "llm_runner_mid_1h", 1.80, 0.90
    elif tf == "15m":
        profile, trigger_r, lock_r = "llm_fast_intraday_15m", 1.35, 0.65

    if "late" in timing or "extension" in timing:
        profile = f"{profile}_late"
        trigger_r = max(1.10, trigger_r - 0.25)
        lock_r = max(0.40, lock_r - 0.20)
    if "pullback" in timing or entry_style == "pullback" or entry_style == "limit":
        profile = f"{profile}_pullback"
        trigger_r += 0.20
        lock_r += 0.10
    if volume >= 2.0 and mf >= trigger_r:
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
        "risk_pct": round(risk, 6),
        "volume_proxy": round(volume, 6),
        "mfe_r": round(mf, 6),
        "realized_r": round(realized_r(row), 6),
        "would_trigger": bool(mf >= trigger_r),
    }


def counterfactual(row: dict[str, Any]) -> dict[str, Any]:
    prof = dynamic_profile(row)
    rr = realized_r(row)
    lock_r = float(prof["lock_r"])
    outcome = str(row.get("outcome") or "").lower()
    verdict = "no_trigger"
    protected_delta = 0.0
    early_exit_cost = 0.0
    if prof["would_trigger"]:
        if rr < lock_r and outcome in {"stop", "profit_lock_loss", "lost"}:
            verdict = "would_help_protect_loss"
            protected_delta = lock_r - rr
        elif rr < lock_r:
            verdict = "would_improve_realized_r"
            protected_delta = lock_r - rr
        elif rr > lock_r and mfe_r(row) > rr + 0.50:
            verdict = "might_cut_runner_if_too_tight"
            early_exit_cost = rr - lock_r
        else:
            verdict = "neutral_or_already_captured"
    return {
        **prof,
        "verdict": verdict,
        "protected_delta_r": round(max(0.0, protected_delta), 6),
        "early_exit_cost_r": round(max(0.0, early_exit_cost), 6),
    }


def compact(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": row.get("symbol"),
        "timeframe": row.get("timeframe"),
        "side": row.get("side"),
        "status": row.get("status"),
        "outcome": row.get("outcome"),
        "entry": row.get("entry"),
        "exit": row.get("exit"),
        "closed_at": row.get("closed_at"),
        "dynamic_profit_lock_counterfactual": counterfactual(row),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    items = [counterfactual(row) for row in rows]
    triggered = [x for x in items if x["would_trigger"]]
    return {
        "count": len(rows),
        "rows_with_mfe": sum(1 for row in rows if mfe_r(row) > 0),
        "triggered_count": len(triggered),
        "protected_delta_r_sum": round(sum(x["protected_delta_r"] for x in items), 6),
        "early_exit_cost_r_sum": round(sum(x["early_exit_cost_r"] for x in items), 6),
        "verdicts": dict(sorted(Counter(x["verdict"] for x in items).items())),
        "profiles": dict(sorted(Counter(x["profile"] for x in triggered).items())),
    }


def main() -> int:
    REPORTS.mkdir(parents=True, exist_ok=True)
    now = now_utc()
    all_rows = load_jsonl(PAPER_CLOSED)
    closed_rows = []
    for row in all_rows:
        closed_at = parse_ts(row.get("closed_at") or row.get("updated_at"))
        if not closed_at:
            continue
        item = dict(row)
        item["_closed_at_dt"] = closed_at
        closed_rows.append(item)
    rows_48h = [row for row in closed_rows if row["_closed_at_dt"] >= now - timedelta(hours=48)]

    by_tf: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows_48h:
        by_tf[timeframe(row)].append(row)

    rows_with_mfe = [row for row in rows_48h if mfe_r(row) > 0]
    report = {
        "schema_version": "llm_profit_lock_counterfactual_report_v1",
        "generated_at": now.isoformat(),
        "source": str(PAPER_CLOSED),
        "mode": "report_only_no_live_stop_change",
        "window_hours": 48,
        "summary": summarize(rows_48h),
        "by_timeframe": {k: summarize(v) for k, v in sorted(by_tf.items())},
        "data_quality": {
            "mfe_available": bool(rows_with_mfe),
            "mfe_rows": len(rows_with_mfe),
            "closed_rows_48h": len(rows_48h),
            "gap": "llm_paper_closed_rows_need_max_favorable_R_or_max_favorable_pct_for_full_counterfactual"
            if not rows_with_mfe else None,
        },
        "top_would_help": [
            compact(row) for row in sorted(rows_with_mfe, key=lambda x: counterfactual(x)["protected_delta_r"], reverse=True)[:30]
            if counterfactual(row)["protected_delta_r"] > 0
        ],
        "top_might_cut_runner": [
            compact(row) for row in sorted(rows_with_mfe, key=lambda x: counterfactual(x)["early_exit_cost_r"], reverse=True)[:30]
            if counterfactual(row)["early_exit_cost_r"] > 0
        ],
        "notes": [
            "This report is observational only and does not change LLM or V4 live exits.",
            "If data_quality.mfe_available is false, add MFE/MAE tracking to the LLM paper lifecycle before promoting adaptive lock rules.",
        ],
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(OUT), "summary": report["summary"], "data_quality": report["data_quality"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

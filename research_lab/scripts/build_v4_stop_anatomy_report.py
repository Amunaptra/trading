#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


ROOT = Path(os.environ.get("TRADING_ROOT") or Path(__file__).resolve().parents[2])
CLOSED = ROOT / "execution_layer_v4/runtime/closed_trades.jsonl"
REPORTS = ROOT / "research_lab/reports"
OUT = REPORTS / "v4_stop_anatomy_report.json"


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


def text_blob(row: dict[str, Any]) -> str:
    values: list[str] = []
    for key in (
        "entry_style",
        "entry_timing_label",
        "late_entry_risk",
        "setup_entry_intent",
        "stop_source",
        "exit_order_behavior",
        "profile_strength_reason",
    ):
        values.append(str(row.get(key) or ""))
    for key in ("reason", "invalidation", "profile_strength_reason"):
        value = row.get(key)
        if isinstance(value, list):
            values.extend(str(item) for item in value)
        elif isinstance(value, dict):
            values.append(json.dumps(value, ensure_ascii=False, sort_keys=True))
        else:
            values.append(str(value or ""))
    telemetry = row.get("research_telemetry")
    if isinstance(telemetry, dict):
        for key in ("reason", "entry_style", "entry_timing_label", "late_entry_risk"):
            values.append(str(telemetry.get(key) or ""))
    return " ".join(values).lower()


def structure_contract(row: dict[str, Any]) -> dict[str, Any]:
    for key in ("llm_structure_stop_contract", "shadow_structure_stop_contract", "structure_stop_contract"):
        value = row.get(key)
        if isinstance(value, dict):
            return value
    telemetry = row.get("research_telemetry")
    if isinstance(telemetry, dict):
        for key in ("llm_structure_stop_contract", "shadow_structure_stop_contract", "structure_stop_contract"):
            value = telemetry.get(key)
            if isinstance(value, dict):
                return value
    return {}


def classify(row: dict[str, Any]) -> tuple[str, list[str]]:
    blob = text_blob(row)
    stop_source = str(row.get("stop_source") or "").lower()
    behavior = str(row.get("exit_order_behavior") or "").lower()
    entry_style = str(row.get("entry_style") or "").lower()
    late_risk = str(row.get("late_entry_risk") or "").lower()
    contract = structure_contract(row)
    tags: list[str] = []

    if behavior == "profit_lock_stop_market_fallback" or stop_source == "profit_lock_stop_market_fallback":
        tags.append("profit_lock_stop_market_fallback")

    if "late_extension" in blob or "watch_late_anchor" in blob or late_risk == "high":
        tags.append("late_extension_or_chase")

    if "pullback" in entry_style or bool(row.get("pullback_required")) or "pullback" in blob or "retest" in blob:
        tags.append("pullback_or_retest")

    if "stale" in blob or "expired" in blob or "waiting_v4_fill" in blob or "pending_entry" in blob:
        tags.append("pending_or_stale_entry")

    if "oversold" in blob or "overbought" in blob or "reaction_risk" in blob:
        tags.append("reaction_risk")

    if contract:
        proof = str(contract.get("proof") or row.get("structure_stop_proof") or "").lower()
        reason = str(contract.get("reason") or row.get("structure_stop_reason") or "").lower()
        if proof == "pass":
            tags.append("structure_stop_contract_passed")
        elif proof == "fail":
            tags.append("structure_stop_contract_failed")
        elif "too_close" in reason or "inside" in reason or "structure" in reason:
            tags.append("structure_stop_contract_present")

    if stop_source == "original_plan_stop":
        tags.append("original_plan_stop")
    elif stop_source == "profit_lock_stop":
        tags.append("profit_lock_stop")
    elif stop_source == "loss_stop_lock":
        tags.append("loss_stop_lock")
    elif stop_source == "price_inferred_plan_stop":
        tags.append("price_inferred_plan_stop")

    if not tags:
        tags.append("unclassified_stop")

    if "profit_lock_stop_market_fallback" in tags:
        primary = "profit_lock_stop_market_fallback"
    elif "late_extension_or_chase" in tags and "pullback_or_retest" in tags:
        primary = "late_pullback_stop"
    elif "late_extension_or_chase" in tags:
        primary = "late_chase_stop"
    elif "reaction_risk" in tags:
        primary = "reaction_risk_stop"
    elif "structure_stop_contract_failed" in tags:
        primary = "structure_stop_rejected_but_closed"
    elif "structure_stop_contract_passed" in tags:
        primary = "structure_stop_passed_but_stopped"
    elif "pullback_or_retest" in tags:
        primary = "pullback_stop"
    elif "original_plan_stop" in tags:
        primary = "plain_plan_stop"
    else:
        primary = tags[0]
    return primary, tags


def source_label(row: dict[str, Any]) -> str:
    value = str(row.get("source_label") or row.get("source") or "").strip()
    return value or "Unknown"


def compact(row: dict[str, Any], primary: str, tags: list[str]) -> dict[str, Any]:
    order = row.get("outcome_order") if isinstance(row.get("outcome_order"), dict) else {}
    contract = structure_contract(row)
    return {
        "closed_at": row.get("closed_at"),
        "id": row.get("id"),
        "symbol": row.get("symbol"),
        "source": source_label(row),
        "engine": row.get("engine"),
        "timeframe": row.get("timeframe"),
        "side": row.get("side"),
        "primary_class": primary,
        "tags": tags,
        "outcome": row.get("outcome"),
        "stop_source": row.get("stop_source"),
        "exit_order_behavior": row.get("exit_order_behavior"),
        "exit_order_type": order.get("type") or order.get("orderType"),
        "exit_client_id": order.get("clientOrderId") or order.get("clientAlgoId"),
        "entry_style": row.get("entry_style"),
        "late_entry_risk": row.get("late_entry_risk"),
        "pullback_required": row.get("pullback_required"),
        "realized_pnl_usdt": num(row.get("realized_pnl_usdt")),
        "net_pnl_usdt": num(row.get("net_pnl_usdt")),
        "realized_r": num(row.get("realized_r")),
        "latency_seconds": num(row.get("latency_seconds")),
        "reason": row.get("reason"),
        "structure_stop_proof": contract.get("proof") or row.get("structure_stop_proof"),
        "structure_stop_reason": contract.get("reason") or row.get("structure_stop_reason"),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    net = sum(num(row.get("net_pnl_usdt")) for row in rows)
    realized = sum(num(row.get("realized_pnl_usdt")) for row in rows)
    rr_values = [num(row.get("realized_r")) for row in rows if row.get("realized_r") not in (None, "")]
    return {
        "count": len(rows),
        "net_pnl_usdt": round(net, 8),
        "realized_pnl_usdt": round(realized, 8),
        "avg_net_pnl_usdt": round(net / len(rows), 8) if rows else 0.0,
        "avg_realized_r": round(sum(rr_values) / len(rr_values), 8) if rr_values else 0.0,
    }


def build(hours: int, limit_examples: int) -> dict[str, Any]:
    generated_at = now_utc()
    cutoff = generated_at - timedelta(hours=hours)
    all_rows = load_jsonl(CLOSED)
    scoped = []
    for row in all_rows:
        closed_at = parse_ts(row.get("closed_at"))
        if not closed_at or closed_at < cutoff:
            continue
        if str(row.get("outcome") or "").lower() != "stop":
            continue
        scoped.append(row)

    classified: list[tuple[dict[str, Any], str, list[str]]] = []
    for row in scoped:
        primary, tags = classify(row)
        classified.append((row, primary, tags))

    by_primary: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_engine: dict[str, list[dict[str, Any]]] = defaultdict(list)
    tag_counts: Counter[str] = Counter()
    examples: list[dict[str, Any]] = []
    for row, primary, tags in classified:
        by_primary[primary].append(row)
        by_source[source_label(row)].append(row)
        by_engine[str(row.get("engine") or "-")].append(row)
        tag_counts.update(tags)
        examples.append(compact(row, primary, tags))

    examples.sort(key=lambda item: (item["net_pnl_usdt"], item.get("closed_at") or ""))

    action_hints = []
    for primary, rows in sorted(by_primary.items(), key=lambda item: summarize(item[1])["net_pnl_usdt"]):
        if primary == "late_pullback_stop":
            hint = "Recheck extended pullback proof on fresh losers; tune retest/current-volume/turn-confirmation only if these rows are post-fix."
        elif primary == "profit_lock_stop_market_fallback":
            hint = "Inspect profit_lock.failed_active_stop_trigger_close events; this is stop outcome with MARKET fallback evidence."
        elif primary == "structure_stop_passed_but_stopped":
            hint = "Replay structure stop proof; if stop touched then reversed, widen buffer or require stronger RR only for this profile."
        elif primary == "plain_plan_stop":
            hint = "Look for missing timing/structure telemetry; plain stops without tags need better source evidence before policy changes."
        else:
            hint = "Review examples before changing policy."
        action_hints.append({"class": primary, "summary": summarize(rows), "hint": hint})

    report = {
        "schema_version": "v4_stop_anatomy_report_v1",
        "generated_at": generated_at.isoformat(),
        "source_path": str(CLOSED),
        "window_hours": hours,
        "cutoff": cutoff.isoformat(),
        "summary": summarize([row for row, _primary, _tags in classified]),
        "by_primary_class": {key: summarize(value) for key, value in sorted(by_primary.items())},
        "by_source": {key: summarize(value) for key, value in sorted(by_source.items())},
        "by_engine": {key: summarize(value) for key, value in sorted(by_engine.items())},
        "tag_counts": dict(tag_counts),
        "worst_examples": examples[:limit_examples],
        "action_hints": action_hints,
        "notes": [
            "This report is observational only; it does not block or alter execution.",
            "Primary outcome remains stop. Execution details such as profit_lock_stop_market_fallback are sub-categories.",
        ],
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=int, default=48)
    parser.add_argument("--limit-examples", type=int, default=40)
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()
    report = build(args.hours, args.limit_examples)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "out": str(out),
        "summary": report["summary"],
        "by_primary_class": report["by_primary_class"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

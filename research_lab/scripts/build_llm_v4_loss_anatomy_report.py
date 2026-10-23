#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
CLOSED_TRADES = ROOT / "execution_layer_v4" / "runtime" / "closed_trades.jsonl"
OUT = ROOT / "research_lab" / "reports" / "llm_v4_loss_anatomy_latest.json"
ARCHIVE_DIR = ROOT / "research_lab" / "reports" / "llm_v4_loss_anatomy"


def parse_time(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def decimal_value(value: Any) -> Decimal:
    try:
        if value in (None, ""):
            return Decimal("0")
        return Decimal(str(value))
    except Exception:
        return Decimal("0")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8-sig", errors="ignore") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if isinstance(obj, dict):
                    rows.append(obj)
    except FileNotFoundError:
        pass
    return rows


def is_llm_row(row: dict[str, Any]) -> bool:
    source_label = str(row.get("source_label") or row.get("source") or "").strip().upper()
    identity_version = str(row.get("execution_identity_version") or "")
    identity = str(row.get("execution_identity") or "")
    source_signal = row.get("source_signal")
    source_signal_source = ""
    if isinstance(source_signal, dict):
        source_signal_source = str(source_signal.get("source") or "")
    return (
        source_label == "LLM"
        or identity_version == "llm_v4_mirror_identity_v1"
        or identity.startswith("llm_v4:")
        or source_signal_source == "llm_signal_trader_lab"
    )


def reason_blob(row: dict[str, Any]) -> str:
    values: list[str] = []
    for key in (
        "reason",
        "close_reason",
        "decision_reason",
        "entry_reason",
        "source_reason",
        "invalidation",
    ):
        value = row.get(key)
        if isinstance(value, list):
            values.extend(str(item) for item in value)
        elif isinstance(value, dict):
            values.append(json.dumps(value, ensure_ascii=False, sort_keys=True))
        elif value not in (None, ""):
            values.append(str(value))
    for key in ("llm_telemetry", "research_telemetry", "telemetry", "plan", "source_signal", "execution_reason"):
        value = row.get(key)
        if isinstance(value, dict):
            values.append(json.dumps(value, ensure_ascii=False, sort_keys=True))
        elif value not in (None, ""):
            values.append(str(value))
    return "; ".join(values)


def root_class(row: dict[str, Any]) -> str:
    outcome = str(row.get("outcome") or "").lower()
    blob = reason_blob(row).lower()
    net = decimal_value(row.get("net_pnl_usdt"))
    if any(token in outcome for token in ("profit_lock_loss", "protective_market_loss")):
        return "execution_profit_lock_path"
    if "profit_lock" in outcome and net < 0:
        return "execution_profit_lock_path"
    if any(
        token in blob
        for token in (
            "reversal_break",
            "exhaustion_reversal",
            "opposite_watch_side",
            "lost_live_impulse_or_reversal_confirmation",
            "break_watch_trigger_structure",
            "watch_trigger_failed_retest",
            "reaction_risk_retest_entry",
            "same_direction_extreme",
        )
    ):
        return "reversal_break_reaction"
    if any(token in blob for token in ("early_formation", "early_open_impulse", "opening_impulse", "fresh_live_impulse_start")):
        return "early_momentum_formation"
    if "fallback" in blob:
        return "fallback_path"
    if net < 0:
        return "other_loss"
    return "other_win"


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "losses": 0, "wins": 0, "net": Decimal("0")})
    for row in rows:
        klass = root_class(row)
        net = decimal_value(row.get("net_pnl_usdt"))
        item = out[klass]
        item["count"] += 1
        item["net"] += net
        if net < 0:
            item["losses"] += 1
        elif net > 0:
            item["wins"] += 1
    return {
        key: {
            "count": value["count"],
            "losses": value["losses"],
            "wins": value["wins"],
            "net": round(float(value["net"]), 8),
        }
        for key, value in sorted(out.items(), key=lambda item: float(item[1]["net"]))
    }


def compact(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": row.get("symbol"),
        "engine": row.get("engine"),
        "timeframe": row.get("timeframe"),
        "side": row.get("side"),
        "outcome": row.get("outcome"),
        "net_pnl_usdt": round(float(decimal_value(row.get("net_pnl_usdt"))), 8),
        "realized_pnl_usdt": round(float(decimal_value(row.get("realized_pnl_usdt"))), 8),
        "closed_at": row.get("closed_at"),
        "root_class": root_class(row),
        "reason_excerpt": reason_blob(row)[:600],
    }


def build(hours: float, worst_limit: int) -> dict[str, Any]:
    rows = read_jsonl(CLOSED_TRADES)
    llm_rows = [row for row in rows if is_llm_row(row)]
    closed_times = [parse_time(row.get("closed_at")) for row in rows]
    closed_times = [dt for dt in closed_times if dt is not None]
    max_closed_at = max(closed_times) if closed_times else datetime.now(timezone.utc)
    cutoff = max_closed_at - timedelta(hours=hours)
    llm_window = [row for row in llm_rows if (parse_time(row.get("closed_at")) or datetime.min.replace(tzinfo=timezone.utc)) >= cutoff]
    all_net = sum((decimal_value(row.get("net_pnl_usdt")) for row in llm_rows), Decimal("0"))
    window_net = sum((decimal_value(row.get("net_pnl_usdt")) for row in llm_window), Decimal("0"))
    worst_rows = sorted(llm_window, key=lambda row: decimal_value(row.get("net_pnl_usdt")))[:worst_limit]
    return {
        "version": "llm_v4_loss_anatomy_v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "computed_from": str(CLOSED_TRADES),
        "source_filter": "source_label=LLM OR execution_identity_version=llm_v4_mirror_identity_v1 OR execution_identity starts llm_v4 OR source_signal.source=llm_signal_trader_lab",
        "max_closed_at": max_closed_at.isoformat(),
        "window_hours": hours,
        "window_cutoff": cutoff.isoformat(),
        "llm_all": {"count": len(llm_rows), "net": round(float(all_net), 8)},
        "llm_window": {"count": len(llm_window), "net": round(float(window_net), 8)},
        "classes_all": summarize(llm_rows),
        "classes_window": summarize(llm_window),
        "worst_window": [compact(row) for row in worst_rows],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=float, default=48.0)
    parser.add_argument("--worst-limit", type=int, default=20)
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--archive-dir", default=str(ARCHIVE_DIR))
    parser.add_argument("--no-archive", action="store_true")
    args = parser.parse_args()
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    report = build(max(args.hours, 0.1), max(args.worst_limit, 1))
    archive_path = None
    if not args.no_archive:
        archive_dir = Path(args.archive_dir)
        archive_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        archive_path = archive_dir / f"llm_v4_loss_anatomy_{stamp}.json"
        archive_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report["archive_path"] = str(archive_path)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(output), "archive_path": str(archive_path) if archive_path else None, "llm_window": report["llm_window"], "classes_window": report["classes_window"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

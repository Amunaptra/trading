#!/usr/bin/env python3
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path("/srv/ai-server/trading")
CLOSED = ROOT / "execution_layer_v4/runtime/closed_trades.jsonl"
INTENTS = ROOT / "execution_layer_v4/runtime/order_intents.jsonl"
KLINES = ROOT / "ws_collector/data/klines"
OUT = ROOT / "execution_layer_v4/reports/profit_lock_tp_reach_analysis_20260603.json"


def dec(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None or value == "":
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def ts_ms(value: Any) -> int | None:
    if not value:
        return None
    try:
        return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp() * 1000)
    except Exception:
        return None


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except Exception:
                continue
            if isinstance(item, dict):
                rows.append(item)
    return rows


def avg(values: list[float | None]) -> float | None:
    clean = [v for v in values if isinstance(v, (int, float))]
    return round(sum(clean) / len(clean), 6) if clean else None


def bucket_r(value: float | None) -> str:
    if value is None:
        return "unknown"
    if value < 0.25:
        return "<0.25R"
    if value < 0.5:
        return "0.25-0.5R"
    if value < 0.75:
        return "0.5-0.75R"
    if value < 1.0:
        return "0.75-1R"
    if value < 1.5:
        return "1-1.5R"
    return ">=1.5R"


def is_profit_lock_family(outcome: Any) -> bool:
    return str(outcome or "").lower() in {"profit_lock", "profit_lock_fee_loss"}


def normalize_outcome(row: dict[str, Any]) -> str:
    outcome = str(row.get("outcome") or row.get("closed_reason") or "unknown").strip().lower()
    try:
        net = float(dec(row.get("net_pnl_usdt")))
    except Exception:
        net = 0.0
    try:
        rr = float(dec(row.get("realized_r")))
    except Exception:
        rr = 0.0
    if outcome in {"profit_lock_loss"}:
        return "profit_lock"
    if outcome in {"stop_win"}:
        return "stop"
    if outcome == "closed":
        if net > 0 or (row.get("net_pnl_usdt") is None and rr > 0):
            return "profit_lock"
        if net < 0 or (row.get("net_pnl_usdt") is None and rr < 0):
            return "stop"
    return outcome


def main() -> None:
    intents_by_hash = {str(row.get("plan_hash")): row for row in read_jsonl(INTENTS) if row.get("plan_hash")}
    states_by_symbol: dict[str, list[dict[str, Any]]] = defaultdict(list)
    missing_plan = 0
    for row in read_jsonl(CLOSED):
        plan_hash = str(row.get("plan_hash") or "")
        intent = intents_by_hash.get(plan_hash) or {}
        plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
        if not plan:
            missing_plan += 1
        symbol = str(row.get("symbol") or "").upper()
        side = str(row.get("side") or "").lower()
        entry = dec(row.get("entry_price"))
        stop = dec(plan.get("stop"))
        tp1 = dec(plan.get("tp1"))
        tp2 = dec(plan.get("tp2"))
        opened = ts_ms(row.get("opened_at"))
        closed = ts_ms(row.get("closed_at"))
        states_by_symbol[symbol].append(
            {
                "row": row,
                "plan": plan,
                "side": side,
                "entry": entry,
                "stop": stop,
                "tp1": tp1,
                "tp2": tp2,
                "opened": opened,
                "closed": closed,
                "fav": entry,
                "bars_used": 0,
            }
        )

    # Stream each symbol file once. Keeping every symbol's full 5m history in
    # Python objects previously pushed this batch job above 14 GB RSS.
    for symbol, states in states_by_symbol.items():
        path = KLINES / symbol / "5m.jsonl"
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8-sig") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    bar = json.loads(line)
                    bar_open = int(bar.get("open_time") or 0)
                    bar_close = int(bar.get("close_time") or 0)
                except Exception:
                    continue
                for state in states:
                    opened = state["opened"]
                    closed = state["closed"]
                    if not opened or not closed or bar_open > closed or bar_close < opened:
                        continue
                    state["bars_used"] += 1
                    if state["side"] == "long":
                        state["fav"] = max(state["fav"], dec(bar.get("high")))
                    elif state["side"] == "short":
                        state["fav"] = min(state["fav"], dec(bar.get("low")))

    analysis: list[dict[str, Any]] = []
    missing_kline = 0
    for symbol in sorted(states_by_symbol):
        for state in states_by_symbol[symbol]:
            row = state["row"]
            plan = state["plan"]
            side = state["side"]
            entry = state["entry"]
            stop = state["stop"]
            tp1 = state["tp1"]
            tp2 = state["tp2"]
            fav = state["fav"]
            bars_used = state["bars_used"]
            if not bars_used:
                missing_kline += 1

            if side == "long":
                tp1_touched = bool(tp1 and fav >= tp1)
                tp2_touched = bool(tp2 and fav >= tp2)
                risk = abs(entry - stop) if stop else Decimal("0")
                mfe_r = (fav - entry) / risk if risk else None
                mfe_pct = (fav - entry) / entry * 100 if entry else Decimal("0")
            elif side == "short":
                tp1_touched = bool(tp1 and fav <= tp1)
                tp2_touched = bool(tp2 and fav <= tp2)
                risk = abs(stop - entry) if stop else Decimal("0")
                mfe_r = (entry - fav) / risk if risk else None
                mfe_pct = (entry - fav) / entry * 100 if entry else Decimal("0")
            else:
                tp1_touched = False
                tp2_touched = False
                mfe_r = None
                mfe_pct = Decimal("0")

            locked_r = float(dec(row.get("locked_r"))) if row.get("locked_r") is not None else None
            realized_r = float(dec(row.get("realized_r"))) if row.get("realized_r") is not None else None
            analysis.append(
                {
                "id": row.get("id"),
                "symbol": symbol,
                "engine": row.get("engine"),
                "timeframe": row.get("timeframe"),
                "side": side,
                "outcome": normalize_outcome(row),
                "opened_at": row.get("opened_at"),
                "closed_at": row.get("closed_at"),
                "entry": str(entry),
                "stop": str(stop),
                "tp1": str(tp1),
                "tp2": str(tp2),
                "fav_price": str(fav),
                "mfe_pct": float(mfe_pct),
                "mfe_r": float(mfe_r) if mfe_r is not None else None,
                "tp1_touched_by_5m": tp1_touched,
                "tp2_touched_by_5m": tp2_touched,
                "locked_r": locked_r,
                "realized_r": realized_r,
                "net_pnl_usdt": float(dec(row.get("net_pnl_usdt"))),
                "bars_used": bars_used,
                "has_plan": bool(plan),
                }
            )

    profit_lock_rows = [row for row in analysis if is_profit_lock_family(row.get("outcome"))]
    by_engine: dict[str, dict[str, Any]] = {}
    for engine in sorted({str(row.get("engine") or "unknown") for row in analysis}):
        group = [row for row in analysis if str(row.get("engine") or "unknown") == engine]
        pl_group = [row for row in group if is_profit_lock_family(row.get("outcome"))]
        by_engine[engine] = {
            "closed": len(group),
            "outcomes": dict(Counter(row.get("outcome") for row in group)),
            "profit_lock_count": len(pl_group),
            "pl_tp1_touched": sum(1 for row in pl_group if row["tp1_touched_by_5m"]),
            "pl_tp2_touched": sum(1 for row in pl_group if row["tp2_touched_by_5m"]),
            "pl_avg_locked_r": avg([row["locked_r"] for row in pl_group]),
            "pl_avg_mfe_r": avg([row["mfe_r"] for row in pl_group]),
            "avg_net_pnl": avg([row["net_pnl_usdt"] for row in group]),
        }

    report = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source": "closed_trades + order_intents source_plan + ws_collector 5m klines",
        "summary": {
            "closed_total": len(analysis),
            "missing_plan": missing_plan,
            "missing_kline": missing_kline,
            "outcomes": dict(Counter(row.get("outcome") for row in analysis)),
            "profit_lock": {
                "count": len(profit_lock_rows),
                "tp1_touched_by_5m": sum(1 for row in profit_lock_rows if row["tp1_touched_by_5m"]),
                "tp2_touched_by_5m": sum(1 for row in profit_lock_rows if row["tp2_touched_by_5m"]),
                "tp1_not_touched": sum(1 for row in profit_lock_rows if not row["tp1_touched_by_5m"]),
                "avg_locked_r": avg([row["locked_r"] for row in profit_lock_rows]),
                "avg_mfe_r": avg([row["mfe_r"] for row in profit_lock_rows]),
                "avg_net_pnl_usdt": avg([row["net_pnl_usdt"] for row in profit_lock_rows]),
                "mfe_r_buckets": dict(Counter(bucket_r(row["mfe_r"]) for row in profit_lock_rows)),
                "locked_r_buckets": dict(Counter(bucket_r(row["locked_r"]) for row in profit_lock_rows)),
            },
            "by_engine": by_engine,
        },
        "examples": sorted(
            profit_lock_rows,
            key=lambda row: (row["tp1_touched_by_5m"], row["mfe_r"] if row["mfe_r"] is not None else -9),
            reverse=True,
        )[:25],
        "rows": analysis,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "out": str(OUT), "profit_lock": report["summary"]["profit_lock"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

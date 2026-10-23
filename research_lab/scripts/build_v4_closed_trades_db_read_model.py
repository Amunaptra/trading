#!/usr/bin/env python3
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import duckdb


ROOT = Path("/srv/ai-server/trading")
DB_PATH = ROOT / "data_lake" / "duckdb" / "trading_research.duckdb"
PARITY_PATH = ROOT / "research_lab" / "reports" / "v4_db_migration_parity_report.json"
OUT = ROOT / "research_lab" / "reports" / "v4_closed_trades_db_read_model.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def dec(value: Any, default: str = "0") -> Decimal:
    try:
        if value in (None, ""):
            return Decimal(default)
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal(default)


def as_float(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except Exception:
        return None


def parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def closed_sort_key(row: dict[str, Any]) -> float:
    dt = parse_time(row.get("closed_at") or row.get("updated_at"))
    return dt.timestamp() if dt else 0


def pnl(row: dict[str, Any]) -> Decimal:
    if row.get("net_pnl_usdt") not in (None, ""):
        return dec(row.get("net_pnl_usdt"))
    return dec(row.get("realized_pnl_usdt"))


def is_profit_lock(row: dict[str, Any]) -> bool:
    outcome = str(row.get("outcome") or row.get("outcome_display") or "").lower()
    if outcome in {"be", "be_stop"}:
        return False
    return "profit" in outcome or "lock" in outcome


def compact(row: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "id",
        "symbol",
        "source_label",
        "source_detail",
        "v4_mirror_source",
        "strategy_source",
        "source_layer",
        "plan_source_layer",
        "engine",
        "timeframe",
        "side",
        "status",
        "outcome",
        "entry_price",
        "exit_price",
        "last_price",
        "qty",
        "realized_pnl_usdt",
        "net_pnl_usdt",
        "commission_usdt",
        "realized_r",
        "trigger_profit_usdt",
        "trigger_profit_r",
        "trigger_pnl_usdt",
        "trigger_r",
        "locked_profit_usdt",
        "locked_profit_r",
        "locked_pnl_usdt",
        "locked_r",
        "latency_seconds",
        "closed_at",
        "updated_at",
        "plan_hash",
    ]
    out = {key: row.get(key) for key in keys if key in row}
    out["binance_closed_at"] = row.get("closed_at")
    out["v4_synced_at"] = row.get("updated_at")
    return out


def engine_performance(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("engine") or "-")].append(row)
    out = []
    for engine, items in sorted(grouped.items()):
        outcomes = Counter(str(row.get("outcome") or "-").lower() for row in items)
        total = len(items)
        net = sum((pnl(row) for row in items), Decimal("0"))
        tp1 = outcomes.get("tp1", 0)
        tp2 = outcomes.get("tp2", 0)
        stop = outcomes.get("stop", 0)
        be_stop = outcomes.get("be_stop", 0) + outcomes.get("be", 0)
        profit_lock = sum(1 for row in items if is_profit_lock(row))
        expired = outcomes.get("expired", 0)
        other = max(0, total - tp1 - tp2 - stop - be_stop - profit_lock - expired)
        wins = sum(1 for row in items if pnl(row) > 0)
        out.append(
            {
                "engine": engine,
                "total": total,
                "winrate_pct": round((wins / total) * 100, 2) if total else 0,
                "tp1": tp1,
                "tp2": tp2,
                "stop": stop,
                "be_stop": be_stop,
                "profit_lock": profit_lock,
                "expired": expired,
                "other": other,
                "accounted_total": tp1 + tp2 + stop + be_stop + profit_lock + expired + other,
                "net_pnl_usdt": round(float(net), 8),
                "expectancy_usdt": round(float(net / Decimal(total)), 8) if total else 0,
            }
        )
    return out


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    wins = sum(1 for row in rows if pnl(row) > 0)
    losses = sum(1 for row in rows if pnl(row) < 0)
    flat = total - wins - losses
    net = sum((pnl(row) for row in rows), Decimal("0"))
    gross = sum((dec(row.get("realized_pnl_usdt")) for row in rows), Decimal("0"))
    fee = sum((dec(row.get("commission_usdt")) for row in rows), Decimal("0"))
    outcomes = Counter(str(row.get("outcome") or "-").lower() for row in rows)
    return {
        "closed_count": total,
        "wins": wins,
        "losses": losses,
        "flat": flat,
        "winrate_pct": round((wins / total) * 100, 2) if total else 0,
        "net_pnl_usdt": round(float(net), 8),
        "realized_pnl_usdt": round(float(gross), 8),
        "commission_usdt": round(float(fee), 8),
        "outcomes": dict(sorted(outcomes.items())),
    }


def read_parity() -> dict[str, Any]:
    try:
        return json.loads(PARITY_PATH.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        return {"ok": False, "error": str(exc), "path": str(PARITY_PATH)}


def read_rows() -> list[dict[str, Any]]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    rows = con.execute(
        """
        select *
        from lake.v4_closed_trades_canonical
        order by coalesce(closed_at, updated_at, '') desc
        """
    ).fetchall()
    cols = [desc[0] for desc in con.description]
    return [dict(zip(cols, row)) for row in rows]


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    parity = read_parity()
    rows = sorted(read_rows(), key=closed_sort_key, reverse=True)
    payload = {
        "schema_version": "v4_closed_trades_db_read_model_v1",
        "updated_at": utc_now(),
        "ok": bool(parity.get("ok")),
        "status": "ok" if parity.get("ok") else "parity_not_ready",
        "mode": "duckdb_read_model_parallel_not_live_source",
        "source": {
            "duckdb": str(DB_PATH),
            "view": "lake.v4_closed_trades_canonical",
            "parity_report": str(PARITY_PATH),
        },
        "parity": {
            "ok": parity.get("ok"),
            "status": parity.get("status"),
            "diff": parity.get("diff"),
        },
        "summary": summary(rows),
        "engine_performance": engine_performance(rows),
        "closed_trades_limit": "all",
        "closed_trades": [compact(row) for row in rows],
        "notes": [
            "This is a parallel DB-backed read model.",
            "Execution V4 UI can use this source when parity is OK.",
            "The closed_trades list intentionally contains all canonical closed rows so UI totals and date-filtered performance do not fall back to large runtime JSONL reads.",
        ],
    }
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    tmp.replace(OUT)
    print(json.dumps({"status": payload["status"], "ok": payload["ok"], "rows": len(rows), "out": str(OUT)}, ensure_ascii=False))
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

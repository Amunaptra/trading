#!/usr/bin/env python3
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from src.binance_client import BinanceClient
from src.io_utils import append_jsonl, atomic_write_json, read_json, utc_now


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    return None


def _as_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except Exception:
        return None


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            rows.append(item)
    return rows


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    tmp.replace(path)


def _submitted_times(runtime: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for row in _read_jsonl(runtime / "ledger.jsonl"):
        if row.get("event") == "ENTRY_SUBMITTED_ACK" and row.get("plan_hash") and row.get("created_at"):
            out[str(row["plan_hash"])] = str(row["created_at"])
    return out


def _plan_last_event_times(runtime: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for row in _read_jsonl(runtime / "ledger.jsonl"):
        plan_hash = row.get("plan_hash")
        created_at = row.get("created_at")
        if not plan_hash or not created_at:
            continue
        current = _parse_time(out.get(str(plan_hash)))
        candidate = _parse_time(created_at)
        if candidate and (current is None or candidate > current):
            out[str(plan_hash)] = str(created_at)
    return out


def _plan_profit_lock_stops(runtime: Path) -> dict[str, float]:
    out: dict[str, float] = {}
    for row in _read_jsonl(runtime / "ledger.jsonl"):
        if row.get("event") != "STOP_UPDATE_APPLIED":
            continue
        plan_hash = row.get("plan_hash")
        new_stop = _as_float(row.get("new_stop"))
        if plan_hash and new_stop is not None:
            out[str(plan_hash)] = new_stop
    return out


def _risk_usdt(row: dict[str, Any], entry_qty: float | None = None) -> float | None:
    planned = row.get("planned") if isinstance(row.get("planned"), dict) else {}
    entry = _as_float(row.get("entry_price") or planned.get("entry"))
    stop = _as_float(planned.get("stop"))
    qty = abs(_as_float(row.get("quantity")) or entry_qty or 0.0)
    if entry is None or stop is None or qty <= 0:
        return None
    risk_per_unit = abs(stop - entry)
    if risk_per_unit <= 0:
        return None
    return risk_per_unit * qty


def _side(row: dict[str, Any]) -> str:
    return str(row.get("side") or "").lower()


def _trade_qty(trade: dict[str, Any]) -> float:
    return abs(_as_float(trade.get("qty")) or 0.0)


def _trade_price(trade: dict[str, Any]) -> float | None:
    return _as_float(trade.get("price"))


def _is_exit_trade(row: dict[str, Any], trade: dict[str, Any]) -> bool:
    side = _side(row)
    trade_side = str(trade.get("side") or "").upper()
    if side == "long":
        return trade_side == "SELL"
    if side == "short":
        return trade_side == "BUY"
    return False


def _classify_outcome(
    row: dict[str, Any],
    exit_price: float | None,
    pnl_net: float,
    profit_lock_stop: float | None = None,
) -> str:
    planned = row.get("planned") if isinstance(row.get("planned"), dict) else {}
    side = _side(row)
    if exit_price is None:
        return "won" if pnl_net > 0 else "lost" if pnl_net < 0 else "flat"
    stop = _as_float(planned.get("stop"))
    tp1 = _as_float(planned.get("tp1"))
    tp2 = _as_float(planned.get("tp2"))
    tol = abs(exit_price) * 0.001
    profit_lock_tol = abs(exit_price) * 0.003
    if side == "long":
        if tp2 is not None and exit_price >= tp2 - tol:
            return "tp2"
        if tp1 is not None and exit_price >= tp1 - tol:
            return "tp1_or_runner"
        if profit_lock_stop is not None and abs(exit_price - profit_lock_stop) <= profit_lock_tol and pnl_net > 0:
            return "profit_lock_stop"
        if stop is not None and exit_price <= stop + tol:
            return "stop"
    if side == "short":
        if tp2 is not None and exit_price <= tp2 + tol:
            return "tp2"
        if tp1 is not None and exit_price <= tp1 + tol:
            return "tp1_or_runner"
        if profit_lock_stop is not None and abs(exit_price - profit_lock_stop) <= profit_lock_tol and pnl_net > 0:
            return "profit_lock_stop"
        if stop is not None and exit_price >= stop - tol:
            return "stop"
    if abs(pnl_net) < 0.02:
        return "be_or_fee"
    return "won" if pnl_net > 0 else "lost"


def _closed_near_profit_lock(row: dict[str, Any], profit_lock_stop: float | None) -> bool:
    exit_price = _as_float(row.get("exit_price"))
    if exit_price is None or profit_lock_stop is None:
        return False
    return abs(exit_price - profit_lock_stop) <= abs(exit_price) * 0.003


def _fetch_trades(client: BinanceClient, symbol: str, start: datetime, end: datetime) -> dict[str, Any]:
    return client.signed_get(
        "/fapi/v1/userTrades",
        {
            "symbol": symbol,
            "startTime": int(start.timestamp() * 1000),
            "endTime": int(end.timestamp() * 1000),
            "limit": 1000,
        },
    )


def _window(
    row: dict[str, Any],
    submit_times: dict[str, str],
    plan_last_event_times: dict[str, str],
) -> tuple[datetime | None, datetime | None]:
    plan_hash = str(row.get("plan_hash") or "")
    start = _parse_time(row.get("opened_at")) or _parse_time(submit_times.get(plan_hash))
    end_candidates = [
        _parse_time(row.get("closed_at")),
        _parse_time(row.get("archived_at")),
        _parse_time(plan_last_event_times.get(plan_hash)),
    ]
    end = max([item for item in end_candidates if item is not None], default=None)
    if not end:
        return None, None
    if not start:
        timeframe = str(row.get("timeframe") or "")
        hours = 48 if timeframe == "4h" else 8
        start = end - timedelta(hours=hours)
    return start - timedelta(seconds=30), end + timedelta(seconds=90)


def _attribute_row(
    client: BinanceClient,
    runtime: Path,
    row: dict[str, Any],
    submit_times: dict[str, str],
    plan_last_event_times: dict[str, str],
    plan_profit_lock_stops: dict[str, float],
) -> tuple[dict[str, Any], dict[str, Any]]:
    symbol = str(row.get("symbol") or "").upper()
    plan_hash = str(row.get("plan_hash") or "")
    start, end = _window(row, submit_times, plan_last_event_times)
    info: dict[str, Any] = {
        "symbol": symbol,
        "plan_hash": row.get("plan_hash"),
        "status": "skipped",
    }
    if not symbol or not start or not end:
        info["reason"] = "missing_symbol_or_time_window"
        return row, info

    res = _fetch_trades(client, symbol, start, end)
    info["trade_window"] = {"start": start.isoformat(), "end": end.isoformat()}
    if not res.get("ok"):
        info["status"] = "failed"
        info["reason"] = "user_trades_fetch_failed"
        info["response"] = res
        return row, info

    trades = [t for t in (res.get("data") or []) if isinstance(t, dict)]
    if not trades:
        info["reason"] = "no_trades_in_window"
        return row, info

    realized_gross = sum(_as_float(t.get("realizedPnl")) or 0.0 for t in trades)
    commission = sum(_as_float(t.get("commission")) or 0.0 for t in trades)
    net = realized_gross - commission
    exit_trades = [t for t in trades if _is_exit_trade(row, t)]
    entry_trades = [t for t in trades if not _is_exit_trade(row, t)]
    exit_qty = sum(_trade_qty(t) for t in exit_trades)
    entry_qty = sum(_trade_qty(t) for t in entry_trades)
    exit_notional = sum((_trade_price(t) or 0.0) * _trade_qty(t) for t in exit_trades)
    exit_price = exit_notional / exit_qty if exit_qty > 0 else None
    risk = _risk_usdt(row, entry_qty=entry_qty)
    r_value = net / risk if risk and risk > 0 else None
    profit_lock_stop = plan_profit_lock_stops.get(plan_hash)
    outcome = _classify_outcome(row, exit_price, net, profit_lock_stop=profit_lock_stop)

    updated = dict(row)
    updated["exit_price"] = exit_price
    updated["outcome"] = outcome
    updated["realized"] = {
        "pnl_usdt": net,
        "gross_pnl_usdt": realized_gross,
        "commission_usdt": commission,
        "r": r_value,
        "risk_usdt": risk,
        "source": "binance_userTrades",
        "trade_count": len(trades),
        "entry_trade_count": len(entry_trades),
        "exit_trade_count": len(exit_trades),
        "entry_qty": entry_qty,
        "exit_qty": exit_qty,
        "attributed_at": utc_now(),
    }
    info.update(
        {
            "status": "attributed",
            "outcome": outcome,
            "pnl_usdt": net,
            "gross_pnl_usdt": realized_gross,
            "commission_usdt": commission,
            "r": r_value,
            "risk_usdt": risk,
            "trade_count": len(trades),
            "exit_price": exit_price,
            "profit_lock_stop": profit_lock_stop,
        }
    )
    append_jsonl(
        runtime / "ledger.jsonl",
        {
            "created_at": utc_now(),
            "event": "CLOSED_TRADE_ATTRIBUTED",
            "symbol": symbol,
            "plan_hash": row.get("plan_hash"),
            "outcome": outcome,
            "pnl_usdt": net,
            "r": r_value,
        },
    )
    return updated, info


def main() -> int:
    root = Path(__file__).resolve().parent
    settings = read_json(root / "config" / "settings.json", default={}) or {}
    runtime = Path(settings.get("runtime_dir") or root / "runtime")
    path = runtime / "closed_positions.jsonl"
    rows = _read_jsonl(path)
    client = BinanceClient(settings)
    submit_times = _submitted_times(runtime)
    plan_last_event_times = _plan_last_event_times(runtime)
    plan_profit_lock_stops = _plan_profit_lock_stops(runtime)
    result = {
        "updated_at": utc_now(),
        "action": "attribute_closed_trades_once",
        "rows": [],
    }

    updated_rows: list[dict[str, Any]] = []
    changed = False
    for row in rows:
        realized = row.get("realized") if isinstance(row.get("realized"), dict) else {}
        needs_reattribution = (
            realized.get("source") == "binance_userTrades"
            and row.get("state") == "CLOSED"
            and (
                ((_as_float(realized.get("entry_qty")) or 0.0) > 0 and (_as_float(realized.get("exit_qty")) or 0.0) <= 0)
                or (
                    row.get("outcome") == "won"
                    and _closed_near_profit_lock(row, plan_profit_lock_stops.get(str(row.get("plan_hash") or "")))
                )
            )
        )
        if realized.get("source") == "binance_userTrades" and not needs_reattribution:
            updated_rows.append(row)
            result["rows"].append({"symbol": row.get("symbol"), "plan_hash": row.get("plan_hash"), "status": "already_attributed"})
            continue
        updated, info = _attribute_row(client, runtime, row, submit_times, plan_last_event_times, plan_profit_lock_stops)
        if needs_reattribution:
            info["reattributed_reason"] = "missing_exit_trades_or_profit_lock_label"
        updated_rows.append(updated)
        result["rows"].append(info)
        changed = changed or info.get("status") == "attributed"

    if changed:
        backup = path.with_suffix(".jsonl.bak_before_attribution")
        if path.exists() and not backup.exists():
            backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        _write_jsonl(path, updated_rows)

    result["status"] = "ok"
    result["attributed_count"] = sum(1 for row in result["rows"] if row.get("status") == "attributed")
    atomic_write_json(runtime / "attribute_closed_trades_result.json", result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

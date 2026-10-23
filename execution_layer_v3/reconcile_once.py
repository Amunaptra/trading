#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from pathlib import Path
from typing import Any

from src.binance_client import BinanceClient
from src.io_utils import atomic_write_json, read_json, utc_now
from src.symbol_rules import as_decimal, build_symbol_index, format_decimal


MAIN_CORE_ENGINES = {
    "intraday_long_15m",
    "intraday_short_15m",
    "swing_long_4h",
    "swing_short_4h",
}


def _latest_intent(path: Path, symbol: str, plan_hash: str) -> dict[str, Any] | None:
    latest = None
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("symbol") == symbol and row.get("plan_hash") == plan_hash:
            latest = row
    return latest


def _find_position(rows: list[dict[str, Any]], symbol: str) -> dict[str, Any] | None:
    for row in rows:
        if row.get("symbol") == symbol and as_decimal(row.get("positionAmt"), "0") != 0:
            return row
    return None


def _classify_algo_orders(open_algos: list[dict[str, Any]], plan_hash: str) -> dict[str, Any]:
    stop_orders = []
    tp1_orders = []
    tp2_orders = []
    other_orders = []
    suffix = plan_hash[:12]
    for row in open_algos or []:
        client_id = str(row.get("clientAlgoId") or "")
        order_type = row.get("orderType")
        if order_type == "STOP_MARKET":
            stop_orders.append(row)
        elif client_id.startswith("v3tp1_") or (order_type == "TAKE_PROFIT_MARKET" and f"_{suffix}" in client_id and not client_id.startswith("v3tp2_")):
            tp1_orders.append(row)
        elif client_id.startswith("v3tp2_"):
            tp2_orders.append(row)
        elif order_type == "TAKE_PROFIT_MARKET":
            other_orders.append(row)
        else:
            other_orders.append(row)
    return {
        "stop_orders": stop_orders,
        "tp1_orders": tp1_orders,
        "tp2_orders": tp2_orders,
        "other_orders": other_orders,
        "stop_count": len(stop_orders),
        "tp1_count": len(tp1_orders),
        "tp2_count": len(tp2_orders),
        "other_count": len(other_orders),
    }


def _side_from_amt(position_amt: Decimal) -> str:
    if position_amt > 0:
        return "long"
    if position_amt < 0:
        return "short"
    return ""


def _pnl_abs(side: str, entry: Decimal, price: Decimal) -> Decimal:
    if side == "long":
        return price - entry
    if side == "short":
        return entry - price
    return Decimal("0")


def _risk_abs(side: str, entry: Decimal, initial_stop: Decimal) -> Decimal:
    if side == "long":
        return entry - initial_stop
    if side == "short":
        return initial_stop - entry
    return Decimal("0")


def _stop_improves(side: str, candidate: Decimal, current_stop: Decimal, price: Decimal, min_improve: Decimal) -> bool:
    if side == "long":
        return candidate > current_stop + min_improve and candidate < price
    if side == "short":
        return candidate < current_stop - min_improve and candidate > price
    return False


def _round_price(value: Decimal, tick: Decimal, direction: str) -> Decimal:
    if tick <= 0:
        return value
    rounding = ROUND_UP if direction == "up" else ROUND_DOWN
    return (value / tick).to_integral_value(rounding=rounding) * tick


def _hard_profit_lock_candidate(plan: dict[str, Any], side: str, entry: Decimal, price: Decimal, current_stop: Decimal) -> dict[str, Any]:
    initial_stop = as_decimal(plan.get("initial_stop") or plan.get("stop"), "0")
    risk = _risk_abs(side, entry, initial_stop)
    open_profit = _pnl_abs(side, entry, price)
    if entry <= 0 or risk <= 0 or open_profit <= 0:
        return {"active": False, "reason": "not_in_profit_or_invalid_risk"}

    unrealized_r = open_profit / risk
    engine = str(plan.get("engine") or "")
    timeframe = str(plan.get("timeframe") or "")
    is_4h = "4h" in engine.lower() or timeframe.lower() == "4h"

    if is_4h:
        tiers = [
            (Decimal("4.00"), Decimal("2.00"), "high"),
            (Decimal("2.50"), Decimal("1.50"), "mid"),
            (Decimal("1.50"), Decimal("1.00"), "start"),
        ]
    else:
        tiers = [
            (Decimal("3.00"), Decimal("1.50"), "high"),
            (Decimal("2.00"), Decimal("1.00"), "mid"),
            (Decimal("1.20"), Decimal("0.75"), "start"),
        ]

    lock_r = None
    tier_name = None
    for threshold, tier_lock_r, name in tiers:
        if unrealized_r >= threshold:
            lock_r = tier_lock_r
            tier_name = name
            break
    if lock_r is None:
        return {
            "active": False,
            "reason": "below_timeframe_threshold",
            "unrealized_r": float(unrealized_r),
            "is_4h": is_4h,
        }

    if lock_r >= unrealized_r:
        lock_r = max(Decimal("0.01"), unrealized_r * Decimal("0.50"))

    lock_abs = risk * lock_r
    candidate = entry + lock_abs if side == "long" else entry - lock_abs
    min_improve = entry * Decimal("0.0003")
    return {
        "active": _stop_improves(side, candidate, current_stop, price, min_improve),
        "reason": "candidate_improves_stop",
        "candidate_stop": str(candidate),
        "unrealized_r": float(unrealized_r),
        "lock_r": float(lock_r),
        "tier": tier_name,
        "is_4h": is_4h,
        "min_improve": str(min_improve),
    }


def _hard_profit_lock_thresholds(plan: dict[str, Any], side: str, entry: Decimal, quantity: Decimal) -> dict[str, Any]:
    initial_stop = as_decimal(plan.get("initial_stop") or plan.get("stop"), "0")
    risk = _risk_abs(side, entry, initial_stop)
    engine = str(plan.get("engine") or "")
    timeframe = str(plan.get("timeframe") or "")
    is_4h = "4h" in engine.lower() or timeframe.lower() == "4h"
    start_r = Decimal("1.50") if is_4h else Decimal("1.20")
    start_profit_abs = risk * start_r
    start_price = entry + start_profit_abs if side == "long" else entry - start_profit_abs
    return {
        "is_4h": is_4h,
        "start_r": float(start_r),
        "risk_per_unit": str(risk),
        "quantity_abs": str(abs(quantity)),
        "risk_usdt": str(risk * abs(quantity)),
        "start_profit_per_unit": str(start_profit_abs),
        "start_profit_usdt": str(start_profit_abs * abs(quantity)),
        "start_price": str(start_price),
    }


def _smart_profit_lock_candidate(plan: dict[str, Any], side: str, entry: Decimal, price: Decimal, current_stop: Decimal, tp1_hit: bool) -> dict[str, Any]:
    engine = str(plan.get("engine") or "").lower()
    if engine in MAIN_CORE_ENGINES:
        return {"active": False, "reason": "main_core_uses_hard_profit_lock"}
    if not tp1_hit:
        return {"active": False, "reason": "tp1_not_hit"}

    if entry <= 0:
        return {"active": False, "reason": "invalid_entry"}
    open_profit_pct = (_pnl_abs(side, entry, price) / entry) * Decimal("100")
    if open_profit_pct <= 0:
        return {"active": False, "reason": "not_in_profit"}

    lock_pct = max(Decimal("0.25"), open_profit_pct * Decimal("0.35"))
    lock_pct = min(lock_pct, Decimal("3.00"))
    candidate = entry * (Decimal("1") + lock_pct / Decimal("100")) if side == "long" else entry * (Decimal("1") - lock_pct / Decimal("100"))
    min_improve = entry * Decimal("0.0005")
    return {
        "active": _stop_improves(side, candidate, current_stop, price, min_improve),
        "reason": "candidate_improves_stop",
        "candidate_stop": str(candidate),
        "open_profit_pct": float(open_profit_pct),
        "lock_pct": float(lock_pct),
        "min_improve": str(min_improve),
    }


def _fetch_bars(settings: dict[str, Any], symbol: str, timeframe: str, limit: int) -> list[dict[str, Any]]:
    import urllib.request

    url = f"http://127.0.0.1:8000/ws-collector/snapshot?symbol={symbol}&timeframe={timeframe}&limit={int(limit)}"
    try:
        with urllib.request.urlopen(url, timeout=3.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        snap = payload.get("snapshot", payload)
        return list((((snap.get("symbols") or {}).get(symbol) or {}).get(timeframe)) or [])
    except Exception:
        return []


def _pro_trailing_candidate(settings: dict[str, Any], plan: dict[str, Any], side: str, price: Decimal, current_stop: Decimal, tp1_hit: bool) -> dict[str, Any]:
    if not plan.get("trailing_enabled", True):
        return {"active": False, "reason": "trailing_disabled"}
    if plan.get("trailing_after", "tp1") == "tp1" and not tp1_hit:
        return {"active": False, "reason": "tp1_not_hit"}
    if plan.get("trailing_mode", "swing_high_low") != "swing_high_low":
        return {"active": False, "reason": "unsupported_trailing_mode"}

    symbol = str(plan.get("symbol") or "")
    timeframe = str(plan.get("timeframe") or "5m")
    atr = as_decimal(plan.get("atr14"), "0")
    lookback = int(plan.get("trailing_swing_lookback") or 10)
    if not symbol or atr <= 0:
        return {"active": False, "reason": "missing_symbol_or_atr"}

    bars = _fetch_bars(settings, symbol, timeframe, max(lookback + 2, 5))
    recent = bars[-(lookback + 1):-1] if len(bars) > lookback else bars[:-1]
    lows = [as_decimal(b.get("low"), "0") for b in recent if as_decimal(b.get("low"), "0") > 0]
    highs = [as_decimal(b.get("high"), "0") for b in recent if as_decimal(b.get("high"), "0") > 0]
    if not lows or not highs:
        return {"active": False, "reason": "not_enough_bars", "bar_count": len(bars)}

    buffer = atr * Decimal("0.15")
    min_improve = atr * Decimal("0.05")
    if side == "long":
        swing_low = max(lows)
        candidate = swing_low - buffer
        anchor = str(swing_low)
    else:
        swing_high = min(highs)
        candidate = swing_high + buffer
        anchor = str(swing_high)

    return {
        "active": _stop_improves(side, candidate, current_stop, price, min_improve),
        "reason": "candidate_improves_stop",
        "candidate_stop": str(candidate),
        "lookback": lookback,
        "atr": str(atr),
        "buffer": str(buffer),
        "min_improve": str(min_improve),
        "anchor": anchor,
        "bar_count": len(bars),
    }


def _classify_state(position_open: bool, protection: dict[str, Any], lifecycle: dict[str, Any], recommended: tuple[str, dict[str, Any]] | None) -> tuple[str, list[str]]:
    reasons: list[str] = []
    if not position_open:
        return "CLOSED", ["no_open_exchange_position"]
    if protection.get("stop_count", 0) <= 0:
        reasons.append("missing_stop_algo")
    if protection.get("tp1_count", 0) <= 0 and not lifecycle.get("tp1_hit"):
        reasons.append("missing_tp1_algo")
    # Existing TON test has no TP2 because it predates TP2 split; future flows should have it.
    if protection.get("tp2_expected") and protection.get("tp2_count", 0) <= 0:
        reasons.append("missing_tp2_algo")
    if reasons:
        return "UNPROTECTED_OPEN", reasons
    if recommended:
        return "NEEDS_STOP_UPDATE", [recommended[0]]
    if lifecycle.get("tp2_hit"):
        return "TP2_ZONE_OPEN", ["tp2_price_reached_but_position_still_open"]
    if lifecycle.get("tp1_hit"):
        return "TP1_HIT_PROTECTED", ["tp1_price_reached"]
    return "PROTECTED_OPEN", ["stop_and_tp_orders_present"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--symbol")
    parser.add_argument("--plan-hash")
    args, _ = parser.parse_known_args(argv)

    root = Path(__file__).resolve().parent
    settings = read_json(root / "config" / "settings.json", default={})
    runtime = Path(settings.get("runtime_dir") or root / "runtime")
    entry_result = read_json(runtime / "entry_submit_result.json", default={}) or {}
    protect_result = read_json(runtime / "protect_position_result.json", default={}) or {}
    symbol = args.symbol or (entry_result.get("intent") or {}).get("symbol") or protect_result.get("symbol")
    plan_hash = args.plan_hash or (entry_result.get("intent") or {}).get("plan_hash") or protect_result.get("plan_hash")

    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "reconcile_once",
        "mode": "read_only",
        "symbol": symbol,
        "plan_hash": plan_hash,
    }

    if not symbol or not plan_hash:
        result["status"] = "blocked"
        result["reasons"] = ["missing_symbol_or_plan_hash"]
        atomic_write_json(runtime / "reconcile_result.json", result)
        if symbol:
            atomic_write_json(runtime / "positions" / str(symbol) / "reconcile_result.json", result)
            atomic_write_json(runtime / "positions" / str(symbol) / "state.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    intent = _latest_intent(runtime / "order_intents.jsonl", symbol, plan_hash)
    if not intent:
        result["status"] = "blocked"
        result["reasons"] = ["intent_snapshot_not_found"]
        atomic_write_json(runtime / "reconcile_result.json", result)
        atomic_write_json(runtime / "positions" / str(symbol) / "reconcile_result.json", result)
        atomic_write_json(runtime / "positions" / str(symbol) / "state.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    plan = dict(intent.get("source_plan") or {})
    plan.update(intent.get("strategy") or {})
    plan["symbol"] = symbol
    plan["initial_stop"] = plan.get("stop")

    client = BinanceClient(settings)
    pos_res = client.signed_get("/fapi/v2/positionRisk", {"symbol": symbol})
    open_algo_res = client.signed_get("/fapi/v1/openAlgoOrders", {"symbol": symbol})
    exchange_info = client.exchange_info(
        settings["exchange_info_cache_path"],
        int(settings.get("exchange_info_cache_seconds", 7200)),
    )
    symbol_rule = build_symbol_index(exchange_info).get(str(symbol)) or {}
    tick_size = as_decimal((symbol_rule.get("rules") or {}).get("tick_size"), "0")
    positions = pos_res.get("data") if pos_res.get("ok") else []
    position = _find_position(positions or [], symbol)
    open_algos = open_algo_res.get("data") if open_algo_res.get("ok") else []
    algo_class = _classify_algo_orders(open_algos or [], plan_hash)

    if not position:
        state, state_reasons = _classify_state(False, algo_class, {}, None)
        result.update(
            {
                "status": "closed_or_no_position",
                "state": state,
                "state_reasons": state_reasons,
                "position_open": False,
                "open_algo_orders": open_algos,
                "algo_classification": algo_class,
            }
        )
        atomic_write_json(runtime / "reconcile_result.json", result)
        atomic_write_json(runtime / "positions_state.json", result)
        atomic_write_json(runtime / "positions" / str(symbol) / "reconcile_result.json", result)
        atomic_write_json(runtime / "positions" / str(symbol) / "state.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    position_amt = as_decimal(position.get("positionAmt"), "0")
    side = _side_from_amt(position_amt)
    entry_price = as_decimal(position.get("entryPrice"), "0")
    mark_price = as_decimal(position.get("markPrice"), "0")
    current_stop = None
    stop_algo = None
    tp_algos = []
    for row in algo_class["stop_orders"]:
        if row.get("orderType") == "STOP_MARKET":
            stop_algo = row
            current_stop = as_decimal(row.get("triggerPrice"), "0")
    tp_algos = algo_class["tp1_orders"] + algo_class["tp2_orders"] + algo_class["other_orders"]
    if current_stop is None or current_stop <= 0:
        current_stop = as_decimal(plan.get("stop"), "0")

    tp1 = as_decimal(plan.get("tp1"), "0")
    tp2 = as_decimal(plan.get("tp2"), "0")
    initial_qty = as_decimal(((intent.get("orders") or {}).get("entry") or {}).get("quantity"), "0")
    partial_tp1_pct = as_decimal(plan.get("partial_tp1_pct"), "0")
    reduced_after_tp1 = False
    if initial_qty > 0 and partial_tp1_pct > 0:
        expected_after_tp1 = initial_qty * (Decimal("1") - partial_tp1_pct)
        reduced_after_tp1 = abs(position_amt) <= expected_after_tp1 * Decimal("1.01")
    tp1_hit_by_price = (mark_price >= tp1) if side == "long" else (mark_price <= tp1)
    tp1_hit = bool(tp1_hit_by_price or reduced_after_tp1)
    tp2_hit = (mark_price >= tp2) if side == "long" else (mark_price <= tp2)
    live_entry = entry_price if entry_price > 0 else as_decimal(plan.get("entry"), "0")
    risk = _risk_abs(side, live_entry, as_decimal(plan.get("initial_stop"), "0"))
    open_profit = _pnl_abs(side, live_entry, mark_price)
    current_r = open_profit / risk if risk > 0 else Decimal("0")
    thresholds = _hard_profit_lock_thresholds(plan, side, live_entry, position_amt)
    unrealized_pnl_usdt = open_profit * abs(position_amt)

    hard = _hard_profit_lock_candidate(plan, side, live_entry, mark_price, current_stop)
    smart = _smart_profit_lock_candidate(plan, side, live_entry, mark_price, current_stop, tp1_hit)
    trailing = _pro_trailing_candidate(settings, plan, side, mark_price, current_stop, tp1_hit)
    break_even = {"active": False, "reason": "tp1_not_hit"}
    if tp1_hit and plan.get("break_even_after_tp1"):
        be_stop = as_decimal(plan.get("break_even_stop") or plan.get("entry"), "0")
        stop_round_direction = "down" if side == "long" else "up"
        rounded_be_stop = _round_price(be_stop, tick_size, stop_round_direction)
        break_even = {
            "active": _stop_improves(side, rounded_be_stop, current_stop, mark_price, max(live_entry * Decimal("0.0001"), tick_size)),
            "reason": "candidate_improves_stop",
            "candidate_stop": format_decimal(rounded_be_stop),
            "raw_candidate_stop": str(be_stop),
            "source": "break_even_after_tp1",
        }
    candidates = [
        ("break_even_after_tp1", break_even),
        ("hard_profit_lock", hard),
        ("smart_profit_lock", smart),
        ("pro_trailing", trailing),
    ]
    active_candidates = [(name, c) for name, c in candidates if c.get("active") and c.get("candidate_stop")]
    recommended = None
    if active_candidates:
        if side == "long":
            recommended = max(active_candidates, key=lambda item: as_decimal(item[1]["candidate_stop"]))
        else:
            recommended = min(active_candidates, key=lambda item: as_decimal(item[1]["candidate_stop"]))
    lifecycle = {
        "tp1_hit": tp1_hit,
        "tp1_hit_by_price": tp1_hit_by_price,
        "tp1_hit_by_position_reduction": reduced_after_tp1,
        "initial_quantity": str(initial_qty),
        "tp2_hit": tp2_hit,
        "current_r": float(current_r),
        "r_entry_basis": "exchange_entry_price",
        "risk_abs": str(risk),
        "open_profit_abs": str(open_profit),
        "unrealized_pnl_usdt_calc": str(unrealized_pnl_usdt),
        "exchange_unrealized_pnl_usdt": position.get("unRealizedProfit"),
    }
    algo_class["tp2_expected"] = bool(intent.get("orders", {}).get("take_profit_2"))
    state, state_reasons = _classify_state(True, algo_class, lifecycle, recommended)

    result.update(
        {
            "status": "open",
            "state": state,
            "state_reasons": state_reasons,
            "position_open": True,
            "position": {
                "symbol": symbol,
                "side": side,
                "positionAmt": position.get("positionAmt"),
                "entryPrice": position.get("entryPrice"),
                "markPrice": position.get("markPrice"),
                "unRealizedProfit": position.get("unRealizedProfit"),
                "leverage": position.get("leverage"),
                "marginType": position.get("marginType"),
                "notional": position.get("notional"),
            },
            "plan_snapshot": plan,
            "protection": {
                "stop_algo": stop_algo,
                "tp_algo_count": len(tp_algos),
                "algo_classification": algo_class,
                "tp_algos": tp_algos,
                "current_stop": str(current_stop),
            },
            "lifecycle": lifecycle,
            "profit_lock": {
                "hard_profit_lock": hard,
                "break_even_after_tp1": break_even,
                "hard_profit_lock_thresholds": thresholds,
                "smart_profit_lock": smart,
                "pro_trailing": trailing,
                "recommended_stop_update": {
                    "reason": recommended[0],
                    "new_stop": recommended[1]["candidate_stop"],
                }
                if recommended
                else None,
                "apply_stop_update": False,
            },
        }
    )
    atomic_write_json(runtime / "reconcile_result.json", result)
    atomic_write_json(runtime / "positions_state.json", result)
    atomic_write_json(runtime / "positions" / str(symbol) / "reconcile_result.json", result)
    atomic_write_json(runtime / "positions" / str(symbol) / "state.json", result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

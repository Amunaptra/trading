from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from src.binance_client import BinanceClient

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "runtime"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_settings() -> dict[str, Any]:
    return load_json(ROOT / "config" / "settings.json", {})


def load_baseline() -> dict[str, Any]:
    return load_json(RUNTIME / "demo_account_reset" / "current_baseline.json", {})


def load_post_baseline_intents(baseline_at: datetime) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    p = RUNTIME / "order_intents.jsonl"
    if not p.exists():
        return out
    for line in p.read_text(errors="ignore").splitlines():
        try:
            d = json.loads(line)
        except Exception:
            continue
        created = parse_ts(d.get("created_at"))
        if not created or created < baseline_at:
            continue
        if not d.get("symbol") or not d.get("plan_hash"):
            continue
        out.append(d)
    return out


def side_qty_delta(trade: dict[str, Any]) -> Decimal:
    q = Decimal(str(trade.get("qty") or "0"))
    side = str(trade.get("side") or "").upper()
    if side == "BUY":
        return q
    if side == "SELL":
        return -q
    return Decimal("0")


def main() -> int:
    settings = load_settings()
    baseline = load_baseline()
    baseline_at = parse_ts(baseline.get("created_at"))

    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "v4_demo_degraded_state_once",
        "mode": "observe_only",
        "demo_only": True,
        "ok": False,
        "reasons": [],
        "baseline": baseline,
        "positions": [],
        "symbols": [],
        "endpoint_status": {},
    }

    if settings.get("environment") != "binance_futures_demo":
        result["reasons"].append("environment_not_binance_futures_demo")
        atomic_write(RUNTIME / "demo_degraded_positions_state.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    if not baseline_at:
        result["reasons"].append("baseline_missing_or_invalid")
        atomic_write(RUNTIME / "demo_degraded_positions_state.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    intents = load_post_baseline_intents(baseline_at)
    result["post_baseline_intent_count"] = len(intents)

    symbols = sorted({str(x.get("symbol")).upper() for x in intents if x.get("symbol")})
    result["symbols"] = symbols

    client = BinanceClient(settings)

    positions = []
    endpoint_status = {}

    # Hot-path optimization: openOrders/openAlgoOrders are account-wide reads on Binance demo.
    # Read them once per degraded-state build, then split by symbol instead of repeating
    # the same private endpoints for every post-baseline symbol. userTrades remains
    # symbol-scoped because it is the source of post-baseline net position inference.
    global_open_orders_res = client.open_orders()
    global_open_algo_res = client.open_algo_orders()
    global_open_orders = global_open_orders_res.get("data") if isinstance(global_open_orders_res.get("data"), list) else []
    global_open_algos = global_open_algo_res.get("data") if isinstance(global_open_algo_res.get("data"), list) else []
    result["endpoint_optimization"] = "global_open_orders_open_algos_v1"
    result["global_endpoint_status"] = {
        "openOrders": {"ok": global_open_orders_res.get("ok"), "error": global_open_orders_res.get("error")},
        "openAlgoOrders": {"ok": global_open_algo_res.get("ok"), "error": global_open_algo_res.get("error")},
    }

    for symbol in symbols:
        trades_res = client.user_trades(symbol, 100)
        open_orders_res = global_open_orders_res
        open_algo_res = global_open_algo_res

        endpoint_status[symbol] = {
            "userTrades": {"ok": trades_res.get("ok"), "error": trades_res.get("error")},
            "openOrders": {"ok": open_orders_res.get("ok"), "error": open_orders_res.get("error"), "source": "global_account_read"},
            "openAlgoOrders": {"ok": open_algo_res.get("ok"), "error": open_algo_res.get("error"), "source": "global_account_read"},
            "allAlgoOrders": {"ok": None, "error": None, "source": "skipped_hot_path"},
        }

        trades = trades_res.get("data") if isinstance(trades_res.get("data"), list) else []
        post_trades = []
        for t in trades:
            t_ms = t.get("time")
            try:
                t_dt = datetime.fromtimestamp(int(t_ms) / 1000, tz=timezone.utc)
            except Exception:
                continue
            if t_dt >= baseline_at:
                post_trades.append(t)

        net_qty = sum((side_qty_delta(t) for t in post_trades), Decimal("0"))
        realized = sum((Decimal(str(t.get("realizedPnl") or "0")) for t in post_trades), Decimal("0"))
        commission = sum((Decimal(str(t.get("commission") or "0")) for t in post_trades), Decimal("0"))

        open_orders = [x for x in global_open_orders if str(x.get("symbol") or "").upper() == symbol]
        open_algos = [x for x in global_open_algos if str(x.get("symbol") or "").upper() == symbol]
        all_algos = []

        if net_qty != 0 or open_orders or open_algos:
            positions.append({
                "symbol": symbol,
                "state_source": "demo_degraded_post_baseline_userTrades_openOrders_openAlgoOrders",
                "net_qty_buy_minus_sell": str(net_qty),
                "side_guess": "long" if net_qty > 0 else ("short" if net_qty < 0 else "flat"),
                "post_baseline_trade_count": len(post_trades),
                "realized_pnl_usdt": str(realized),
                "commission_usdt": str(commission),
                "net_realized_pnl_usdt": str(realized - commission),
                "open_order_count": len(open_orders),
                "open_algo_order_count": len(open_algos),
                "all_algo_order_count": len(all_algos),
                "open_orders": open_orders,
                "open_algo_orders": open_algos,
            })

    result["endpoint_status"] = endpoint_status
    result["positions"] = positions
    result["open_position_count"] = sum(1 for x in positions if Decimal(str(x.get("net_qty_buy_minus_sell") or "0")) != 0)
    result["open_order_count"] = sum(int(x.get("open_order_count") or 0) for x in positions)
    result["open_algo_order_count"] = sum(int(x.get("open_algo_order_count") or 0) for x in positions)
    result["ok"] = True

    atomic_write(RUNTIME / "demo_degraded_positions_state.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

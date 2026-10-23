from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
V4_ROOT = ROOT / "execution_layer_v4"
if str(V4_ROOT) not in sys.path:
    sys.path.insert(0, str(V4_ROOT))

from execution_layer_v4.src.binance_client import BinanceClient
from research_lab.alpha_program_v1.cpc_acceptance import ReservationLedger, estimate_cost_acceptance

DEMO_HOST = "demo-fapi.binance.com"
SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")


def now_ms() -> int:
    return int(time.time() * 1000)


def fmt(value: Decimal) -> str:
    return format(value.normalize(), "f")


def quantize(value: Decimal, quantum: Decimal, rounding: str) -> Decimal:
    if quantum <= 0:
        raise RuntimeError("invalid_exchange_quantum")
    return (value / quantum).to_integral_value(rounding=rounding) * quantum


def probe_geometry(side: str, bid: Decimal, ask: Decimal, atr: Decimal,
                   tick: Decimal, entry_band_bp: Decimal = Decimal("15")) -> tuple[Decimal, Decimal, Decimal]:
    """Use the frozen 1.25 ATR/2R geometry at the bounded worst fill."""
    if side not in {"long", "short"} or any(
        not x.is_finite() or x <= 0 for x in (bid, ask, atr, tick)
    ) or bid > ask:
        raise RuntimeError("probe_geometry_invalid")
    if not entry_band_bp.is_finite() or not Decimal("0") < entry_band_bp <= Decimal("15"):
        raise RuntimeError("probe_entry_band_outside_approved_maximum")
    band = entry_band_bp / Decimal("10000")
    distance = Decimal("1.25") * atr
    if side == "long":
        anchor = quantize(ask * (1 + band), tick, ROUND_FLOOR)
        stop = quantize(anchor - distance, tick, ROUND_CEILING)
        target = anchor + 2 * (anchor - stop)
    else:
        anchor = quantize(bid * (1 - band), tick, ROUND_CEILING)
        stop = quantize(anchor + distance, tick, ROUND_FLOOR)
        target = anchor - 2 * (stop - anchor)
    if min(anchor, stop, target) <= 0 or anchor == stop:
        raise RuntimeError("probe_geometry_invalid_after_rounding")
    return anchor, stop, target


def require_ok(response: Any, label: str, data_type: type | tuple[type, ...] | None = None) -> Any:
    if not isinstance(response, dict) or response.get("ok") is not True:
        raise RuntimeError(f"{label}_read_failed")
    data = response.get("data")
    if data_type is not None and not isinstance(data, data_type):
        raise RuntimeError(f"{label}_response_invalid")
    return data


class Journal:
    def __init__(self, path: Path, run_id: str):
        self.path, self.run_id = path, run_id
        path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, event_type: str, payload: dict[str, Any]) -> None:
        row = {
            "schema_version": "CPCDemoChainProbeEventV1",
            "run_id": self.run_id,
            "event_type": event_type,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "classification": "SYNTHETIC_ENGINEERING",
            "payload": payload,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True, separators=(",", ":"), default=str) + "\n")
            handle.flush()
            os.fsync(handle.fileno())


def position_row(client: BinanceClient, symbol: str) -> dict[str, Any] | None:
    rows = require_ok(client.position_risk(symbol), "position_risk", list)
    if not all(isinstance(row, dict) for row in rows):
        raise RuntimeError("position_risk_rows_invalid")
    candidates = [row for row in rows if isinstance(row, dict) and row.get("symbol") == symbol]
    # Binance demo v3 legitimately returns [] for a flat symbol/account.
    if not candidates:
        return None
    nonzero = [row for row in candidates if Decimal(str(row.get("positionAmt") or "0")) != 0]
    return nonzero[0] if nonzero else None


def preflight(client: BinanceClient, symbol: str) -> None:
    if urlparse(str(client.base_url)).hostname != DEMO_HOST:
        raise RuntimeError("exact_demo_hostname_required")
    risk_rows = require_ok(client.position_risk(), "position_risk", list)
    if not all(isinstance(row, dict) for row in risk_rows):
        raise RuntimeError("position_risk_rows_invalid")
    if any(Decimal(str(row.get("positionAmt") or "0")) != 0 for row in risk_rows if isinstance(row, dict)):
        raise RuntimeError("preflight_position_not_flat")
    if require_ok(client.open_orders(), "open_orders", list):
        raise RuntimeError("preflight_open_orders_not_empty")
    if require_ok(client.open_algo_orders(), "open_algo_orders", list):
        raise RuntimeError("preflight_open_algo_orders_not_empty")
    account = require_ok(client.account(), "account", dict)
    if bool(account.get("multiAssetsMargin")):
        raise RuntimeError("multi_assets_margin_not_supported")
    mode = require_ok(client.signed_get("/fapi/v1/positionSide/dual"), "position_mode", dict)
    if bool(mode.get("dualSidePosition")):
        raise RuntimeError("hedge_mode_not_supported")


def public_get(client: BinanceClient, path: str, params: dict[str, Any] | None = None) -> Any:
    return require_ok(client._request("GET", client.public_base_url, path, params, signed=False), path.rsplit("/", 1)[-1])


def exchange_rules(client: BinanceClient, symbol: str, cache_path: Path | None = None) -> dict[str, Decimal]:
    # Execution filters must come from the execution venue, not mainnet.
    data = require_ok(client.signed_get("/fapi/v1/exchangeInfo"), "demo_exchange_info", dict)
    rows = data.get("symbols") if isinstance(data, dict) else None
    row = next((x for x in rows or [] if isinstance(x, dict) and x.get("symbol") == symbol), None)
    if not row:
        raise RuntimeError("fresh_exchange_info_symbol_missing")
    filters = {x.get("filterType"): x for x in row.get("filters", []) if isinstance(x, dict)}
    lot = filters.get("LOT_SIZE") or {}
    price = filters.get("PRICE_FILTER") or {}
    notional = filters.get("MIN_NOTIONAL") or filters.get("NOTIONAL") or {}
    result = {
        "step": Decimal(str(lot.get("stepSize") or "0")),
        "min_qty": Decimal(str(lot.get("minQty") or "0")),
        "tick": Decimal(str(price.get("tickSize") or "0")),
        "min_notional": Decimal(str(notional.get("notional") or notional.get("minNotional") or "0")),
    }
    if any(v <= 0 for v in result.values()):
        raise RuntimeError("fresh_exchange_info_rules_invalid")
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temp = cache_path.with_suffix(".tmp")
        with temp.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, cache_path)
    return result


def atr14(client: BinanceClient, symbol: str) -> tuple[Decimal, Decimal]:
    raw = public_get(client, "/fapi/v1/klines", {"symbol": symbol, "interval": "1h", "limit": 16})
    rows = [row for row in raw if isinstance(row, list) and len(row) > 6 and int(row[6]) < now_ms()][-15:] if isinstance(raw, list) else []
    if len(rows) != 15:
        raise RuntimeError("public_closed_1h_bars_incomplete")
    trs: list[Decimal] = []
    for index in range(1, 15):
        high, low, previous_close = Decimal(str(rows[index][2])), Decimal(str(rows[index][3])), Decimal(str(rows[index - 1][4]))
        trs.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    return sum(trs, Decimal("0")) / Decimal(14), Decimal(str(rows[-1][4]))


def demo_quote_and_commission(client: BinanceClient, symbol: str) -> tuple[dict[str, Any], dict[str, Any]]:
    # Fetch the slower-changing fee before the latency-sensitive quote.
    commission_at = now_ms()
    fee = require_ok(client.signed_get("/fapi/v1/commissionRate", {"symbol": symbol}), "account_commission", dict)
    rate = fee.get("takerCommissionRate")
    if rate is None:
        raise RuntimeError("actual_taker_commission_missing")
    commission = {"execution_environment": "binance_futures_demo", "symbol": symbol,
                  "taker_rate": rate, "observed_at_ms": commission_at,
                  "source_ref": f"account-commission:{symbol}:{commission_at}"}
    book = require_ok(client.signed_get("/fapi/v1/ticker/bookTicker", {"symbol": symbol}), "demo_book", dict)
    received = now_ms()
    event_time = book.get("time")
    if isinstance(event_time, bool) or not isinstance(event_time, int) or event_time <= 0:
        raise RuntimeError("demo_book_event_time_missing")
    quote = {"execution_environment": "binance_futures_demo", "symbol": symbol,
             "best_bid": book.get("bidPrice"), "best_ask": book.get("askPrice"),
             "observed_at_ms": min(received, event_time)}
    return quote, commission


def owned_algo_ids(rows: list[dict[str, Any]], expected: set[str]) -> set[str]:
    return {str(row.get("clientAlgoId") or row.get("clientOrderId") or "") for row in rows if str(row.get("clientAlgoId") or row.get("clientOrderId") or "") in expected}


def cleanup_owned(client: BinanceClient, symbol: str, entry_submitted: bool, entry_id: str,
                  protection_ids: set[str], journal: Journal) -> bool:
    """Never treats a failed read as flat and never cancels an unrelated order."""
    if not entry_submitted:
        return True
    try:
        row = position_row(client, symbol)
        if row is not None:
            qty = Decimal(str(row.get("positionAmt") or "0"))
            close = {"symbol": symbol, "side": "SELL" if qty > 0 else "BUY", "type": "MARKET",
                     "quantity": fmt(abs(qty)), "reduceOnly": "true", "newClientOrderId": entry_id[:-1] + "x"}
            journal.append("OWNED_EXPOSURE_CLOSE_STARTED", close)
            ack = client.submit_order(close)
            journal.append("OWNED_EXPOSURE_CLOSE_ACK", ack)
            if not ack.get("ok"):
                return False
        deadline = time.monotonic() + 8
        while True:
            if position_row(client, symbol) is None:
                break
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.25)
        active = require_ok(client.open_algo_orders(symbol), "cleanup_open_algo_orders", list)
        for row in active:
            cid = str(row.get("clientAlgoId") or row.get("clientOrderId") or "")
            if cid not in protection_ids:
                continue
            algo_id = row.get("algoId")
            response = client.cancel_algo_order(symbol, algo_id=int(algo_id)) if algo_id is not None else client.cancel_algo_order(symbol, client_algo_id=cid)
            journal.append("OWNED_PROTECTION_CANCEL", {"client_id": cid, "response": response})
        return position_row(client, symbol) is None and not owned_algo_ids(
            require_ok(client.open_algo_orders(symbol), "cleanup_verify_algo_orders", list), protection_ids)
    except Exception as exc:
        journal.append("CLEANUP_UNCERTAIN", {"error": str(exc)})
        return False


def run_probe(settings_path: Path, output_dir: Path, symbol: str, side: str, wait_seconds: int,
              client_factory: Callable[[dict[str, Any]], BinanceClient] = BinanceClient,
              entry_band_bp: Decimal = Decimal("15")) -> dict[str, Any]:
    # Keep optional runtime-image dependencies out of module import so safety
    # helpers and tests remain usable. A real probe fails closed if the actual
    # V4 workspace/runtime dependency set is incomplete.
    from execution_layer_v4.submit_entry_once import build_cpc_intent
    from execution_layer_v4.protect_position_once import (
        protection_plan, round_cpc_single_target_trigger_prices, submit_protection,
    )
    from execution_layer_v4.lifecycle_reconcile_once import build_state
    from execution_layer_v4.src.cpc_source_contract import cpc_pre_submit_validation
    base_settings = json.loads(settings_path.read_text(encoding="utf-8"))
    settings = dict(base_settings)
    settings["runtime_dir"] = str(output_dir)
    # Credential source is unchanged; filters are fetched from the demo venue
    # and stored only in this isolated probe output, not synthesized.
    run_seed = hashlib.sha256(f"{symbol}|{side}|{now_ms()}|{output_dir.resolve()}".encode()).hexdigest()
    run_id, entry_id = f"cpcprobe_{run_seed[:16]}", f"v4cpcp_{run_seed[:20]}"
    journal = Journal(output_dir / f"{run_id}.events.jsonl", run_id)
    result: dict[str, Any] = {"schema_version": "CPCDemoChainProbeResultV1", "run_id": run_id,
                              "classification": "SYNTHETIC_ENGINEERING", "status": "STARTED",
                              "symbol": symbol, "side": side, "dynamic_profit_lock_tested": False,
                              "entry_band_bp": str(entry_band_bp)}
    client = client_factory(settings)
    entry_submitted = False
    protection_ids: set[str] = set()
    reservation: tuple[ReservationLedger, dict[str, Any]] | None = None
    try:
        preflight(client, symbol)
        rules_path = output_dir / f"{run_id}.demo_exchange_info.json"
        rules = exchange_rules(client, symbol, rules_path)
        settings["exchange_info_cache_path"] = str(rules_path)
        journal.append("DEMO_FILTERS_CAPTURED", {"symbol": symbol, "cache_path": str(rules_path),
                       "sha256": hashlib.sha256(rules_path.read_bytes()).hexdigest()})
        atr, public_close = atr14(client, symbol)
        quote, commission = demo_quote_and_commission(client, symbol)
        bid, ask = Decimal(str(quote["best_bid"])), Decimal(str(quote["best_ask"]))
        if bid <= 0 or ask < bid:
            raise RuntimeError("demo_quote_invalid")
        anchor, stop, target = probe_geometry(side, bid, ask, atr, rules["tick"], entry_band_bp)
        per_unit_risk = abs(anchor - stop)
        qty = quantize(min(Decimal("1.5") / per_unit_risk, Decimal("500") / anchor), rules["step"], ROUND_FLOOR)
        if qty < rules["min_qty"] or qty * anchor < rules["min_notional"]:
            raise RuntimeError("approved_caps_cannot_meet_exchange_minimum")
        created = now_ms()
        draft_id, candidate_id = f"probe-draft-{run_seed[:16]}", f"probe-candidate-{run_seed[:16]}"
        geometry = {"draft_id": draft_id, "candidate_id": candidate_id, "symbol": symbol,
                    "quantity": fmt(qty), "entry_anchor": fmt(anchor), "stop": fmt(stop), "target": fmt(target)}
        geometry_hash = hashlib.sha256(json.dumps(geometry, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        cost = estimate_cost_acceptance(draft_id=draft_id, candidate_id=candidate_id, geometry=geometry,
            commission=commission, quote=quote, max_cost_r="0.25", adverse_slippage_band_bp=entry_band_bp,
            max_demo_spread_bp="20",
            now_ms=now_ms(), max_quote_age_ms=2000, max_commission_age_ms=60_000)
        journal.append("COST_ACCEPTANCE", cost)
        if cost.get("status") != "ACCEPTED":
            raise RuntimeError(f"cost_acceptance_rejected:{cost.get('reason')}")
        ledger = ReservationLedger(output_dir / "cpc_probe_reservations.sqlite3")
        reserved = ledger.reserve(draft_id=draft_id, candidate_id=candidate_id, geometry_hash=geometry_hash,
                                  risk_usdt=fmt(qty * per_unit_risk), max_positions=1, total_risk_usdt="1.5", accepted_at_ms=now_ms())
        journal.append("PORTFOLIO_RESERVATION", reserved)
        if reserved.get("status") != "ACCEPTED" or reserved.get("state") != "RESERVED":
            raise RuntimeError("portfolio_reservation_rejected")
        reservation = ledger, reserved
        journal.append("ACCOUNT_SETUP_STARTED", {"symbol": symbol, "leverage": 10, "margin_type": "ISOLATED"})
        margin = client.set_margin_type(symbol, "ISOLATED")
        leverage = client.set_leverage(symbol, 10)
        journal.append("ACCOUNT_SETUP_RESULT", {"margin": margin, "leverage": leverage})
        if not margin.get("ok") or not leverage.get("ok"):
            raise RuntimeError("isolated_or_leverage_setup_failed")
        configs = require_ok(client.signed_get("/fapi/v1/symbolConfig", {"symbol": symbol}),
                             "symbol_configuration", list)
        config = next((x for x in configs if x.get("symbol") == symbol), {})
        if int(config.get("leverage") or 0) != 10 or str(config.get("marginType") or "").lower() != "isolated":
            raise RuntimeError("leverage_or_margin_configuration_not_verified")
        source_plan = {"schema_version": "cpc_single_target_source_plan_v1", "target_count": 1,
            "symbol": symbol, "side": side, "engine": "cpc_alpha_program_v1", "timeframe": "1h",
            "entry_execution_model": "bounded_marketable_ioc", "entry_anchor": fmt(anchor), "stop": fmt(stop),
            "target": fmt(target), "quantity": fmt(qty), "draft_id": draft_id, "candidate_id": candidate_id,
            "geometry_hash": geometry_hash, "expires_at_ms": created + 90_000,
            "cost_acceptance_reference": cost["reference"], "portfolio_reservation_reference": reserved["reference"],
            "approval_ref": "operator_delegated_demo_testing_20260913", "leverage": 10, "margin_type": "ISOLATED"}
        candidate = {"symbol": symbol, "side": side, "engine": "cpc_alpha_program_v1", "timeframe": "1h", "source_plan": source_plan}
        intent = build_cpc_intent(settings, candidate)
        order = dict(intent["orders"]["entry"])
        order["newClientOrderId"] = entry_id
        reservation = ledger, ledger.transition(reference=reserved["reference"], draft_id=draft_id,
            candidate_id=candidate_id, to_state="SUBMITTING", at_ms=now_ms())
        gate_reason = cpc_pre_submit_validation(intent, now_ms())
        if gate_reason is not None:
            raise RuntimeError(gate_reason)
        journal.append("ENTRY_SUBMIT_STARTED", {"intent": intent, "request": order})
        entry_submitted = True
        ack = client.submit_order(order)  # exactly one attempt; ambiguous result is never retried
        journal.append("ENTRY_ACK", ack)
        if not ack.get("ok"):
            raise RuntimeError("entry_not_accepted_or_ambiguous")
        query_deadline = time.monotonic() + 4
        while True:
            order_id = require_ok(client.signed_get("/fapi/v1/order", {"symbol": symbol, "origClientOrderId": entry_id}), "entry_query", dict)
            status = str(order_id.get("status") or "")
            if status in {"FILLED", "PARTIALLY_FILLED", "EXPIRED", "CANCELED", "REJECTED"} or time.monotonic() >= query_deadline:
                break
            time.sleep(0.2)
        if status not in {"FILLED", "PARTIALLY_FILLED", "EXPIRED", "CANCELED"}:
            raise RuntimeError(f"entry_terminal_status_uncertain:{status}")
        row = position_row(client, symbol)
        if row is None:
            raise RuntimeError("ioc_no_fill")
        if int(row.get("leverage", config["leverage"]) or 0) != 10 or str(row.get("marginType", config["marginType"]) or "").lower() != "isolated":
            raise RuntimeError("filled_position_leverage_or_margin_not_verified")
        filled = abs(Decimal(str(row.get("positionAmt") or "0")))
        # Keep the approved plan immutable; protection uses the actual position
        # quantity in matched, including partial fills.
        matched = build_state(row, intent["source_plan"], [], {symbol: {"tick_size": rules["tick"]}}, settings)
        plan = round_cpc_single_target_trigger_prices(settings, protection_plan(intent, settings))
        protection_ids = {str(plan["stop_loss"]["newClientOrderId"]), str(plan["take_profit"]["newClientOrderId"])}
        journal.append("PROTECTION_SUBMIT_STARTED", {"filled_quantity": fmt(filled), "plan": plan})
        protected = submit_protection(settings, intent, matched, plan)
        journal.append("PROTECTION_RESULT", protected)
        if not protected.get("ok"):
            raise RuntimeError("v4_submit_protection_failed")
        active = require_ok(client.open_algo_orders(symbol), "protection_verify", list)
        owned = [x for x in active if str(x.get("clientAlgoId") or x.get("clientOrderId") or "") in protection_ids]
        quantities = {Decimal(str(x.get("quantity") or x.get("origQty") or "0")) for x in owned}
        if len(owned) != 2 or quantities != {filled}:
            raise RuntimeError("exchange_full_quantity_sl_single_tp_not_verified")
        lifecycle = build_state(row, intent["source_plan"], active, {symbol: {"tick_size": rules["tick"]}}, settings)
        journal.append("LIFECYCLE_STATE", lifecycle)
        if lifecycle.get("state") != "PROTECTED_OPEN":
            raise RuntimeError("v4_lifecycle_not_protected_open")
        result.update({"status": "CHAIN_VERIFIED_OPEN", "filled_quantity": fmt(filled), "lifecycle": lifecycle,
                       "entry_terminal_status": status, "owned_protection_ids": sorted(protection_ids)})
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            if position_row(client, symbol) is None:
                break
            time.sleep(1)
    except Exception as exc:
        result.update({"status": "FAILED_OR_UNCERTAIN", "error": str(exc)})
        journal.append("PROBE_FAILURE", {"error": str(exc)})
    finally:
        clean = cleanup_owned(client, symbol, entry_submitted, entry_id, protection_ids, journal)
        result["cleanup_verified"] = clean
        if not clean:
            result["status"] = "FAILED_OR_UNCERTAIN"
        if reservation:
            ledger, evidence = reservation
            try:
                reconciliation = {"status": "SUCCESS", "reference": f"probe-cleanup:{run_id}",
                    "observed_at_ms": now_ms(), "candidate_id": candidate_id, "has_open_exposure": not clean}
                if clean:
                    ledger.transition(reference=evidence["reference"], draft_id=draft_id, candidate_id=candidate_id,
                                      to_state="RELEASED", at_ms=now_ms(), reconciliation=reconciliation)
            except Exception as exc:
                result["reservation_release_error"] = str(exc)
                result["status"] = "FAILED_OR_UNCERTAIN"
        if result["status"] == "CHAIN_VERIFIED_OPEN" and clean:
            result["status"] = "SUCCESS"
        journal.append("FINAL_RESULT", result)
        output_dir.mkdir(parents=True, exist_ok=True)
        result_path = output_dir / f"{run_id}.result.json"
        result_path.write_text(json.dumps(result, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
        result["result_path"] = str(result_path)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Explicit synthetic CPC V4 chain probe on Binance Futures DEMO")
    parser.add_argument("--execute-demo-probe", action="store_true")
    parser.add_argument("--settings", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--symbol", required=True, choices=SYMBOLS)
    parser.add_argument("--side", required=True, choices=("long", "short"))
    parser.add_argument("--wait-seconds", type=int, default=0)
    parser.add_argument("--entry-band-bp", type=Decimal, default=Decimal("15"))
    args = parser.parse_args()
    if not args.execute_demo_probe:
        raise SystemExit("explicit_demo_probe_flag_required")
    if not 0 <= args.wait_seconds <= 30:
        raise SystemExit("wait_seconds_must_be_between_0_and_30")
    if not args.entry_band_bp.is_finite() or not Decimal("0") < args.entry_band_bp <= Decimal("15"):
        raise SystemExit("entry_band_must_be_positive_and_at_most_15bp")
    result = run_probe(args.settings, args.output_dir, args.symbol, args.side, args.wait_seconds,
                       entry_band_bp=args.entry_band_bp)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("status") == "SUCCESS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

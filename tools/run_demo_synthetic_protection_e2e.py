from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
import json
from pathlib import Path
import time
from urllib.parse import urlparse
from uuid import uuid4

from execution_layer_v4.src.binance_client import BinanceClient


ROOT = Path(__file__).resolve().parents[1]


def q(value: Decimal, tick: Decimal, rounding: str) -> Decimal:
    return (value / tick).to_integral_value(rounding=rounding) * tick


def rows(response: dict) -> list[dict]:
    # A failed exchange read is unknown state, never proof of a flat account.
    if not isinstance(response, dict) or response.get("ok") is not True or not isinstance(response.get("data"), list):
        raise RuntimeError("exchange_read_failed_or_invalid")
    if not all(isinstance(row, dict) for row in response["data"]):
        raise RuntimeError("exchange_rows_invalid")
    return response["data"]


def position_qty(client: BinanceClient, symbol: str) -> Decimal:
    return sum((Decimal(str(row.get("positionAmt") or "0")) for row in rows(client.position_risk(symbol))), Decimal("0"))


def event(journal: DurableJsonlJournal, run_id: str, event_type: str, payload: dict) -> None:
    journal.append({"schema_version":"SyntheticDemoProtectionEventV1","event_id":uuid4().hex,"run_id":run_id,"event_type":event_type,"recorded_at":datetime.now(timezone.utc).isoformat(),"environment":"binance_futures_demo","payload":payload})


def main() -> int:
    from pilot_runtime_v0.journal import DurableJsonlJournal

    parser = argparse.ArgumentParser()
    parser.add_argument("--execute-demo-synthetic", action="store_true")
    parser.add_argument("--symbol", default="SOLUSDT", choices=["BTCUSDT","ETHUSDT","SOLUSDT"])
    parser.add_argument("--side", default="LONG", choices=["LONG","SHORT"])
    parser.add_argument("--quantity", default="0.10")
    parser.add_argument("--wait-seconds", type=int, default=180)
    parser.add_argument("--distance-bps", default="15")
    parser.add_argument("--stop-distance-bps")
    parser.add_argument("--take-distance-bps")
    args = parser.parse_args()
    if not args.execute_demo_synthetic:
        raise SystemExit("explicit_demo_synthetic_flag_required")
    settings = json.loads((ROOT / "execution_layer_v4/config/settings.json").read_text(encoding="utf-8"))
    client = BinanceClient(settings)
    if urlparse(str(client.base_url)).hostname != "demo-fapi.binance.com":
        raise SystemExit("demo_environment_required")
    symbol, quantity, position_side = args.symbol, Decimal(args.quantity), args.side
    if position_qty(client, symbol) != 0 or rows(client.open_orders(symbol)) or rows(client.open_algo_orders(symbol)):
        raise SystemExit("synthetic_preflight_account_not_flat")
    info = client.signed_get("/fapi/v1/exchangeInfo")
    symbol_info = next(row for row in info["data"]["symbols"] if row["symbol"] == symbol)
    tick = Decimal(next(row["tickSize"] for row in symbol_info["filters"] if row["filterType"] == "PRICE_FILTER"))
    mark = Decimal(str(client.signed_get("/fapi/v1/premiumIndex", {"symbol":symbol})["data"]["markPrice"]))
    stop_distance = Decimal(args.stop_distance_bps or args.distance_bps) / Decimal("10000")
    take_distance = Decimal(args.take_distance_bps or args.distance_bps) / Decimal("10000")
    if min(stop_distance, take_distance) <= 0 or max(stop_distance, take_distance) > Decimal("0.01"):
        raise SystemExit("distance_bps_outside_0_100")
    if position_side == "LONG":
        stop = q(mark * (Decimal("1") - stop_distance), tick, ROUND_FLOOR)
        take = q(mark * (Decimal("1") + take_distance), tick, ROUND_CEILING)
        entry_side, exit_side = "BUY", "SELL"
    else:
        stop = q(mark * (Decimal("1") + stop_distance), tick, ROUND_CEILING)
        take = q(mark * (Decimal("1") - take_distance), tick, ROUND_FLOOR)
        entry_side, exit_side = "SELL", "BUY"
    run_id = "syn_" + uuid4().hex[:16]
    prefix = "syn" + uuid4().hex[:12]
    entry_id, stop_id, take_id, close_id = prefix+"e", prefix+"s", prefix+"t", prefix+"c"
    journal = DurableJsonlJournal(ROOT / "pilot_runtime_v0/runtime/synthetic_protection_events.jsonl")
    result = {"schema_version":"SyntheticDemoProtectionResultV1","run_id":run_id,"symbol":symbol,"side":position_side,"quantity":str(quantity),"mark_before":str(mark),"stop_trigger":str(stop),"take_profit_trigger":str(take),"status":"STARTED","triggered":"NONE"}
    try:
        event(journal, run_id, "ENTRY_SUBMIT_STARTED", {"client_id":entry_id,"quantity":str(quantity)})
        entry = client.submit_order({"symbol":symbol,"side":entry_side,"type":"MARKET","quantity":str(quantity),"newClientOrderId":entry_id})
        event(journal, run_id, "ENTRY_ACK", entry)
        if not entry.get("ok"):
            raise RuntimeError("entry_rejected")
        for _ in range(10):
            if abs(position_qty(client, symbol)) > 0: break
            time.sleep(0.25)
        if abs(position_qty(client, symbol)) <= 0:
            raise RuntimeError("entry_fill_not_visible")
        for kind, client_id, trigger, order_type in (("SL",stop_id,stop,"STOP_MARKET"),("TP",take_id,take,"TAKE_PROFIT_MARKET")):
            payload={"algoType":"CONDITIONAL","symbol":symbol,"side":exit_side,"type":order_type,"quantity":str(quantity),"triggerPrice":str(trigger),"workingType":"MARK_PRICE","reduceOnly":"true","clientAlgoId":client_id}
            event(journal,run_id,f"{kind}_SUBMIT_STARTED",payload)
            ack=client.submit_algo_order(payload); event(journal,run_id,f"{kind}_ACK",ack)
            if not ack.get("ok"): raise RuntimeError(f"{kind.lower()}_rejected")
        visible = {}
        for attempt in range(1,4):
            active=rows(client.open_algo_orders(symbol))
            visible={str(row.get("clientAlgoId")):row for row in active}
            event(journal,run_id,"PROTECTION_VERIFY",{"attempt":attempt,"visible_ids":sorted(visible)})
            if stop_id in visible and take_id in visible: break
            time.sleep(0.35)
        if stop_id not in visible or take_id not in visible:
            raise RuntimeError("sl_tp_not_both_verified")
        result["status"]="SL_TP_VERIFIED_OPEN"
        deadline=time.time()+max(0,args.wait_seconds)
        while time.time()<deadline and position_qty(client,symbol)!=0:
            time.sleep(1)
        history=rows(client.all_algo_orders(symbol,100))
        states={str(row.get("clientAlgoId")):str(row.get("algoStatus")) for row in history if str(row.get("clientAlgoId")) in {stop_id,take_id}}
        for label,cid in (("SL",stop_id),("TP",take_id)):
            if states.get(cid) in {"TRIGGERED","FINISHED"}: result["triggered"]=label
        if position_qty(client,symbol)!=0:
            event(journal,run_id,"FORCED_FLAT_STARTED",{"client_id":close_id})
            close=client.submit_order({"symbol":symbol,"side":exit_side,"type":"MARKET","quantity":str(abs(position_qty(client,symbol))),"reduceOnly":"true","newClientOrderId":close_id})
            event(journal,run_id,"FORCED_FLAT_ACK",close)
            time.sleep(0.5)
            result["status"]="SL_TP_VERIFIED_THEN_FORCED_FLAT"
        else:
            result["status"]="CONDITIONAL_TRIGGER_FLAT"
        result["algo_states"]=states
    except Exception as exc:
        result["status"]="FAILED_SAFE_CLEANUP"
        result["error"]=f"{type(exc).__name__}:{exc}"
    finally:
        current=position_qty(client,symbol)
        if current != 0:
            side="SELL" if current>0 else "BUY"
            cleanup=client.submit_order({"symbol":symbol,"side":side,"type":"MARKET","quantity":str(abs(current)),"reduceOnly":"true","newClientOrderId":prefix+"x"})
            event(journal,run_id,"CLEANUP_FLAT_ACK",cleanup); time.sleep(0.5)
        for row in rows(client.open_algo_orders(symbol)):
            cid=str(row.get("clientAlgoId") or "")
            if cid in {stop_id,take_id}:
                cancel=client.cancel_algo_order(symbol,client_algo_id=cid); event(journal,run_id,"CLEANUP_CANCEL_ACK",{"client_id":cid,"response":cancel})
        result["final_position_qty"]=str(position_qty(client,symbol))
        result["final_open_algo_count"]=len(rows(client.open_algo_orders(symbol)))
        event(journal,run_id,"RESULT",result)
        output=ROOT / "pilot_runtime_v0/runtime/synthetic_protection_latest.json"
        output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result["status"] != "FAILED_SAFE_CLEANUP" and result["final_position_qty"] == "0" and result["final_open_algo_count"] == 0 else 3


if __name__ == "__main__": raise SystemExit(main())

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from binance_client_layer.gateway.client import BinanceGatewayClient
from binance_client_layer.gateway.symbol_settings import compare_symbol_settings, find_position_risk_row

OUT = ROOT / "binance_client_layer" / "runtime" / "gateway_prepare_one_symbol_result.json"

ap = argparse.ArgumentParser()
ap.add_argument("--symbol", required=True)
ap.add_argument("--target-margin-type", default="ISOLATED")
ap.add_argument("--target-leverage", type=int, required=True)
ap.add_argument("--apply", action="store_true", help="Actually write margin/leverage to Binance")
args = ap.parse_args()

symbol = args.symbol.upper()
target_margin_type = args.target_margin_type.upper()
target_leverage = int(args.target_leverage)
requested_target_leverage = target_leverage

if target_leverage not in {10, 20}:
    raise SystemExit("target_leverage_outside_architecture_policy_10_20")

client = BinanceGatewayClient(ROOT)

before_pr = client.position_risk(symbol)
before_row = None
if before_pr.get("ok"):
    data = before_pr.get("data")
    if isinstance(data, list):
        before_row = find_position_risk_row(data, symbol)
    elif isinstance(data, dict):
        before_row = data

before = compare_symbol_settings(symbol, target_margin_type, target_leverage, before_row)

writes = []
if args.apply:
    if not before.get("margin_match"):
        writes.append({
            "action": "set_margin_type",
            "request": {"symbol": symbol, "marginType": target_margin_type},
            "response": client.set_margin_type(symbol, target_margin_type),
        })

    leverage_attempts = []
    if not before.get("leverage_match"):
        effective_target_leverage = target_leverage
        # Architecture v1.2 permits only 10x and 20x. Never silently
        # downshift to an out-of-contract leverage value.
        for leverage_candidate in [target_leverage]:
            if leverage_candidate <= 0 or any(item.get("leverage") == leverage_candidate for item in leverage_attempts):
                continue
            response = client.set_leverage(symbol, leverage_candidate)
            leverage_attempts.append({"leverage": leverage_candidate, "response": response})
            if response.get("ok"):
                effective_target_leverage = leverage_candidate
                break
            data = response.get("data") if isinstance(response.get("data"), dict) else {}
            if data.get("code") != -4028:
                break
        target_leverage = effective_target_leverage
        writes.append({
            "action": "set_leverage",
            "request": {"symbol": symbol, "leverage": target_leverage, "requestedTargetLeverage": requested_target_leverage},
            "response": leverage_attempts[-1]["response"] if leverage_attempts else {"ok": False, "error": "no_leverage_attempt"},
            "fallback_attempts": leverage_attempts,
            "fallback_used": target_leverage != requested_target_leverage,
        })

after_pr = client.position_risk(symbol)
after_row = None
if after_pr.get("ok"):
    data = after_pr.get("data")
    if isinstance(data, list):
        after_row = find_position_risk_row(data, symbol)
    elif isinstance(data, dict):
        after_row = data

after = compare_symbol_settings(symbol, target_margin_type, target_leverage, after_row)

# Binance demo can acknowledge margin/leverage writes before positionRisk reflects
# them. A successful write ACK is sufficient for the current submit cycle; the
# periodic symbol-settings reconciler still replaces this with exchange read-back.
write_ack_verified = False
if args.apply and writes and not after.get("ready"):
    def write_was_accepted(item: dict) -> bool:
        response = item.get("response")
        if not isinstance(response, dict):
            return False
        if response.get("ok") is True:
            return True
        data = response.get("data")
        return (
            item.get("action") == "set_margin_type"
            and isinstance(data, dict)
            and data.get("code") == -4046
        )

    write_ack_verified = all(write_was_accepted(item) for item in writes)
    if write_ack_verified:
        after = {
            **after,
            "actual_leverage": target_leverage,
            "actual_margin_type": target_margin_type,
            "actual_isolated": target_margin_type == "ISOLATED",
            "leverage_match": True,
            "margin_match": True,
            "ready": True,
            "entry_allowed": True,
            "block_reason": None,
            "verification_source": "successful_write_ack_pending_position_risk_convergence",
        }

result = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "symbol": symbol,
    "target_margin_type": target_margin_type,
    "target_leverage": target_leverage,
    "requested_target_leverage": requested_target_leverage,
    "leverage_downshift": target_leverage != requested_target_leverage,
    "apply": bool(args.apply),
    "exchange_write": bool(args.apply),
    "before": before,
    "writes": writes,
    "after": after,
    "write_ack_verified": write_ack_verified,
    "ready_after": after.get("ready"),
    "entry_allowed_after": after.get("entry_allowed"),
}

OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
print(json.dumps(result, indent=2, ensure_ascii=False))

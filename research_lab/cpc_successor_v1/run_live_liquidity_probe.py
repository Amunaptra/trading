"""Read-only current BBO/depth/commission probe for the successor contract."""

from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from research_lab.alpha_program_v1.cpc_v4_gateway import build_cpc_v4_gateway
from research_lab.cpc_successor_v1.liquidity_cost import build_liquidity_cost_evidence


PUBLIC_DEPTH_URL = "https://fapi.binance.com/fapi/v1/depth"


def _public_depth(symbol: str, limit: int = 20) -> tuple[dict[str, Any], dict[str, Any]]:
    requested_at = time.time_ns() // 1_000_000
    query = urllib.parse.urlencode({"symbol": symbol, "limit": limit})
    request = urllib.request.Request(
        f"{PUBLIC_DEPTH_URL}?{query}", headers={"User-Agent": "cpc-successor-readonly/1.0"}
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        payload = json.loads(response.read().decode("utf-8"))
    received_at = time.time_ns() // 1_000_000
    bids, asks = payload.get("bids"), payload.get("asks")
    if not isinstance(bids, list) or not bids or not isinstance(asks, list) or not asks:
        raise ValueError("public_depth_invalid")
    source_ref = f"binance-usdm-public-depth:{symbol}:{requested_at}:{received_at}"
    quote = {
        "symbol": symbol,
        "market_environment": "binance_usdm_public",
        "best_bid": bids[0][0],
        "best_ask": asks[0][0],
        "observed_at_ms": received_at,
        "source_ref": source_ref,
    }
    depth = {
        "symbol": symbol,
        "market_environment": "binance_usdm_public",
        "bids": bids,
        "asks": asks,
        "observed_at_ms": received_at,
        "source_ref": source_ref,
        "exchange_last_update_id": payload.get("lastUpdateId"),
    }
    return quote, depth


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--side", choices=("long", "short"), default="long")
    parser.add_argument("--notional-usdt", type=float, default=100.0)
    parser.add_argument("--risk-distance-pct", type=float, default=1.25)
    parser.add_argument("--gross-target-r", type=float, default=2.0)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    root = args.root.resolve()
    settings = json.loads((root / "execution_layer_v4/config/settings.json").read_text(encoding="utf-8"))
    symbol = args.symbol.upper()
    gateway = build_cpc_v4_gateway(settings)
    static = gateway.capture_candidate_static_evidence(symbol)
    quote, depth = _public_depth(symbol)
    as_of_ms = time.time_ns() // 1_000_000
    reference = (float(quote["best_bid"]) + float(quote["best_ask"])) / 2.0
    risk_distance = reference * args.risk_distance_pct / 100.0
    evidence = build_liquidity_cost_evidence(
        symbol=symbol,
        side=args.side,
        as_of_ms=as_of_ms,
        signal_reference=reference,
        risk_distance=risk_distance,
        gross_target_r=args.gross_target_r,
        entry_notional_usdt=args.notional_usdt,
        quote=quote,
        depth=depth,
        commission=static["commission"],
        max_quote_age_ms=5_000,
        max_depth_age_ms=5_000,
        max_commission_age_ms=60_000,
    )
    report = {
        "schema_version": "CPCSuccessorLiveLiquidityProbeV1",
        "diagnostic_geometry": {
            "notional_usdt": args.notional_usdt,
            "risk_distance_pct": args.risk_distance_pct,
            "gross_target_r": args.gross_target_r,
            "not_a_trade_setup": True,
        },
        "additional_exchange_requests": {
            "public_depth_get": 1,
            "demo_account_commission_get": 1,
            "demo_exchange_info_get": 1,
            "exchange_writes": 0,
        },
        "evidence": evidence,
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "eligible_for_execution": False,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0 if evidence.get("status") != "UNAVAILABLE" else 1


if __name__ == "__main__":
    raise SystemExit(main())

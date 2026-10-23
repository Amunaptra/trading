from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from binance_client_layer.gateway.client import BinanceGatewayClient
from binance_client_layer.gateway.symbol_settings import compare_symbol_settings, find_position_risk_row

OUT = ROOT / "binance_client_layer" / "runtime" / "gateway_prepare_batch_result.json"
BLOCKLIST = ROOT / "binance_client_layer" / "runtime" / "gateway_symbol_settings_blocklist.json"



def load_blocked_symbols() -> set[str]:
    if not BLOCKLIST.exists():
        return set()
    try:
        d = json.loads(BLOCKLIST.read_text())
    except Exception:
        return set()
    return {
        str(sym).upper()
        for sym, row in (d.get("symbols") or {}).items()
        if isinstance(row, dict) and row.get("retry_in_batch") is False
    }

def load_plan() -> dict:
    p = ROOT / "binance_client_layer" / "runtime" / "gateway_symbol_settings_prepare_plan.json"
    return json.loads(p.read_text())


ap = argparse.ArgumentParser()
ap.add_argument("--limit", type=int, default=5)
ap.add_argument("--sleep", type=float, default=0.4)
ap.add_argument("--apply", action="store_true")
args = ap.parse_args()

plan = load_plan()
def has_inspect_action(row: dict) -> bool:
    return any(
        isinstance(a, dict) and a.get("action") == "inspect_symbol_availability"
        for a in row.get("required_actions", [])
    )

blocked_symbols = load_blocked_symbols()

rows = [
    r for r in plan.get("rows", [])
    if r.get("write_required")
    and not has_inspect_action(r)
    and str(r.get("symbol") or "").upper() not in blocked_symbols
]
rows = rows[: args.limit]

client = BinanceGatewayClient(ROOT)

results = []

for row in rows:
    symbol = row["symbol"]
    target_margin_type = row["target_margin_type"]
    target_leverage = int(row["target_leverage"])

    before_pr = client.position_risk(symbol)
    data = before_pr.get("data")
    before_row = find_position_risk_row(data, symbol) if isinstance(data, list) else (data if isinstance(data, dict) else None)
    before = compare_symbol_settings(symbol, target_margin_type, target_leverage, before_row)

    writes = []

    if args.apply:
        if not before.get("margin_match"):
            res = client.set_margin_type(symbol, target_margin_type)
            writes.append({
                "action": "set_margin_type",
                "response_class": res.get("class"),
                "ok": res.get("ok"),
                "http_status": res.get("http_status"),
                "data": res.get("data"),
            })
            time.sleep(args.sleep)

        if not before.get("leverage_match"):
            res = client.set_leverage(symbol, target_leverage)
            writes.append({
                "action": "set_leverage",
                "response_class": res.get("class"),
                "ok": res.get("ok"),
                "http_status": res.get("http_status"),
                "data": res.get("data"),
            })
            time.sleep(args.sleep)

    after_pr = client.position_risk(symbol)
    data = after_pr.get("data")
    after_row = find_position_risk_row(data, symbol) if isinstance(data, list) else (data if isinstance(data, dict) else None)
    after = compare_symbol_settings(symbol, target_margin_type, target_leverage, after_row)

    results.append({
        "symbol": symbol,
        "apply": bool(args.apply),
        "before": before,
        "writes": writes,
        "after": after,
        "ready_after": after.get("ready"),
    })

summary = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "mode": "batch_prepare",
    "apply": bool(args.apply),
    "exchange_write": bool(args.apply),
    "limit": args.limit,
    "sleep": args.sleep,
    "count": len(results),
    "ready_after_count": sum(1 for x in results if x.get("ready_after")),
    "not_ready_after_count": sum(1 for x in results if not x.get("ready_after")),
    "results": results,
}

OUT.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
print(json.dumps(summary, indent=2, ensure_ascii=False))

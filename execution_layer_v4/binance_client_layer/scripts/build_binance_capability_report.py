#!/usr/bin/env python3
import json
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path("/srv/ai-server/trading/execution_layer_v4")
LOOP = ROOT / "binance_client_layer" / "runtime" / "binance_client_loop_summary.json"
HEALTH = ROOT / "binance_client_layer" / "runtime" / "binance_client_health.json"
OUT = ROOT / "binance_client_layer" / "runtime" / "binance_capability_report.json"

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def read_json(p):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return {}

loop = read_json(LOOP)
health = read_json(HEALTH)

endpoint_counts = loop.get("endpoint_error_class_counts", {}) or {}
status_counts = loop.get("status_counts", {}) or {}

def count(endpoint, status):
    return int(endpoint_counts.get(f"{endpoint}|{status}", 0) or 0)

rounds = int(loop.get("rounds") or sum(status_counts.values()) or 0)

def all_success(endpoint):
    return rounds > 0 and count(endpoint, "SUCCESS") == rounds

def all_invalid_account(endpoint):
    return rounds > 0 and count(endpoint, "DEMO_ACCOUNT_UNSUPPORTED_OR_INVALID_ACCOUNT") == rounds

capabilities = {
    "public_time_read": all_success("public_time"),
    "public_exchange_info_read": all_success("public_exchange_info"),
    "private_open_orders_read": all_success("private_open_orders"),
    "private_open_algo_orders_read": all_success("private_open_algo_orders"),
    "private_account_read": all_success("private_account_v2"),
    "private_position_risk_read": all_success("private_position_risk_v2"),
    "private_balance_read": all_success("private_balance_v2"),
}

degraded = {
    "private_account_v2_invalid_account": all_invalid_account("private_account_v2"),
    "private_position_risk_v2_invalid_account": all_invalid_account("private_position_risk_v2"),
    "private_balance_v2_invalid_account": all_invalid_account("private_balance_v2"),
}

pnl_private_available = (
    capabilities["private_account_read"]
    or capabilities["private_position_risk_read"]
    or capabilities["private_balance_read"]
)

if capabilities["private_open_orders_read"] and capabilities["private_open_algo_orders_read"] and not pnl_private_available:
    mode = "demo_order_read_ok_account_pnl_unavailable"
elif pnl_private_available:
    mode = "private_account_pnl_available"
else:
    mode = "private_read_unusable"

report = {
    "updated_at": now_iso(),
    "version": "v4_binance_capability_report_v1",
    "source_health": str(HEALTH),
    "source_loop_summary": str(LOOP),
    "write_to_exchange": False,
    "write_to_v4_core_state": False,
    "base_url": health.get("base_url"),
    "rounds": rounds,
    "status_counts": status_counts,
    "endpoint_error_class_counts": endpoint_counts,
    "capabilities": capabilities,
    "degraded_flags": degraded,
    "decision": {
        "mode": mode,
        "binance_private_pnl_available": pnl_private_available,
        "order_read_available": capabilities["private_open_orders_read"],
        "algo_order_read_available": capabilities["private_open_algo_orders_read"],
        "safe_for_order_state_read": capabilities["private_open_orders_read"] and capabilities["private_open_algo_orders_read"],
        "safe_for_account_pnl_read": pnl_private_available,
        "recommended_next_step": "Do not depend on Binance demo account/positionRisk/balance for open-position PnL."
    }
}

OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False))
print(json.dumps({
    "updated_at": report["updated_at"],
    "mode": report["decision"]["mode"],
    "binance_private_pnl_available": pnl_private_available,
    "order_read_available": report["decision"]["order_read_available"],
    "algo_order_read_available": report["decision"]["algo_order_read_available"],
    "out": str(OUT)
}, indent=2, ensure_ascii=False))

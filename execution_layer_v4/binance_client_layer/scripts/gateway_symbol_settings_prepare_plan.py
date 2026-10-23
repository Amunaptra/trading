from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from binance_client_layer.gateway.client import BinanceGatewayClient  # noqa: E402
from binance_client_layer.gateway.symbol_settings import compare_symbol_settings, find_position_risk_row  # noqa: E402

OUT = ROOT / "binance_client_layer" / "runtime" / "gateway_symbol_settings_prepare_plan.json"


def load_recent_symbols(limit: int = 200) -> list[str]:
    p = ROOT / "runtime" / "order_intents.jsonl"
    if not p.exists():
        return []

    symbols = []
    seen = set()
    for line in reversed(p.read_text(errors="ignore").splitlines()[-limit:]):
        try:
            row = json.loads(line)
        except Exception:
            continue
        sym = str(row.get("symbol") or "").upper()
        if sym and sym not in seen:
            seen.add(sym)
            symbols.append(sym)
    return list(reversed(symbols))


def build_plan_row(row: dict) -> dict:
    actions = []
    out = dict(row)
    try:
        target_leverage = int(out.get("target_leverage") or 0)
        actual_leverage = int(out.get("actual_leverage") or 0)
    except Exception:
        target_leverage = 0
        actual_leverage = 0

    if target_leverage not in {10, 20}:
        out["ready"] = False
        out["entry_allowed"] = False
        out["block_reason"] = "target_leverage_outside_architecture_policy_10_20"

    if not out.get("actual_available"):
        actions.append({
            "action": "inspect_symbol_availability",
            "reason": "positionRisk_row_missing_or_symbol_unavailable",
        })
    else:
        if not out.get("margin_match"):
            actions.append({
                "action": "set_margin_type",
                "symbol": out["symbol"],
                "target_margin_type": out["target_margin_type"],
                "actual_margin_type": out["actual_margin_type"],
            })
        if not out.get("leverage_match"):
            actions.append({
                "action": "set_leverage",
                "symbol": out["symbol"],
                "target_leverage": out["target_leverage"],
                "actual_leverage": out["actual_leverage"],
            })

    return {
        **out,
        "required_actions": actions,
        "write_required": bool(actions),
    }


ap = argparse.ArgumentParser()
ap.add_argument("--symbols", default="")
ap.add_argument("--target-margin-type", default="ISOLATED")
ap.add_argument("--target-leverage", type=int, default=10)
args = ap.parse_args()

symbols = [x.strip().upper() for x in args.symbols.split(",") if x.strip()] or load_recent_symbols()

client = BinanceGatewayClient(ROOT)
pos = client.position_risk()
pos_data = pos.get("data") if pos.get("ok") else []

rows = []
for sym in symbols:
    risk_row = find_position_risk_row(pos_data, sym)
    cmp_row = compare_symbol_settings(sym, args.target_margin_type, args.target_leverage, risk_row)
    rows.append(build_plan_row(cmp_row))

summary = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "mode": "dry_run_plan_only",
    "exchange_write": False,
    "core_state_write": False,
    "target_margin_type": args.target_margin_type.upper(),
    "target_leverage": args.target_leverage,
    "symbols_checked": len(rows),
    "ready_count": sum(1 for x in rows if x.get("ready")),
    "write_required_count": sum(1 for x in rows if x.get("write_required")),
    "inspect_required_count": sum(
        1 for x in rows
        if any(a.get("action") == "inspect_symbol_availability" for a in x.get("required_actions", []))
    ),
    "set_margin_type_required_count": sum(
        1 for x in rows
        if any(a.get("action") == "set_margin_type" for a in x.get("required_actions", []))
    ),
    "set_leverage_required_count": sum(
        1 for x in rows
        if any(a.get("action") == "set_leverage" for a in x.get("required_actions", []))
    ),
    "rows": rows,
}

OUT.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
print(json.dumps(summary, indent=2, ensure_ascii=False)[:12000])

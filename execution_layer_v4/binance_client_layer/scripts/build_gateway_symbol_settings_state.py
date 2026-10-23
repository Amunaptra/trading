from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "binance_client_layer" / "runtime" / "gateway_symbol_settings_prepare_plan.json"
BLOCK = ROOT / "binance_client_layer" / "runtime" / "gateway_symbol_settings_blocklist.json"
OUT = ROOT / "binance_client_layer" / "runtime" / "gateway_symbol_settings_state.json"

plan = json.loads(PLAN.read_text())
block = json.loads(BLOCK.read_text()) if BLOCK.exists() else {"symbols": {}}
blocked = block.get("symbols") or {}

symbols = {}

for r in plan.get("rows", []):
    sym = str(r.get("symbol") or "").upper()
    if not sym:
        continue

    acts = [
        a.get("action")
        for a in r.get("required_actions", [])
        if isinstance(a, dict)
    ]

    status = "READY" if r.get("ready") else "NOT_READY"
    reason = r.get("block_reason")

    if sym in blocked:
        status = "BLOCKED"
        reason = blocked[sym].get("blocked_reason")

    elif "inspect_symbol_availability" in acts:
        status = "INSPECT_REQUIRED"
        reason = "symbol_availability_or_positionRisk_row_missing"

    symbols[sym] = {
        "symbol": sym,
        "status": status,
        "entry_allowed": status == "READY",
        "target_margin_type": r.get("target_margin_type"),
        "target_leverage": r.get("target_leverage"),
        "requested_target_leverage": r.get("requested_target_leverage"),
        "leverage_downshift": r.get("leverage_downshift"),
        "downshift_reason": r.get("downshift_reason"),
        "actual_margin_type": r.get("actual_margin_type"),
        "actual_leverage": r.get("actual_leverage"),
        "actual_isolated": r.get("actual_isolated"),
        "leverage_match": r.get("leverage_match"),
        "margin_match": r.get("margin_match"),
        "reason": reason,
        "required_actions": r.get("required_actions", []),
    }

summary = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "version": "gateway_symbol_settings_state_v1",
    "source_plan": str(PLAN),
    "source_blocklist": str(BLOCK),
    "target_margin_type": plan.get("target_margin_type"),
    "target_leverage": plan.get("target_leverage"),
    "symbol_count": len(symbols),
    "ready_count": sum(1 for x in symbols.values() if x["status"] == "READY"),
    "blocked_count": sum(1 for x in symbols.values() if x["status"] == "BLOCKED"),
    "inspect_required_count": sum(1 for x in symbols.values() if x["status"] == "INSPECT_REQUIRED"),
    "not_ready_count": sum(1 for x in symbols.values() if x["status"] == "NOT_READY"),
    "symbols": symbols,
}

OUT.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")

print(json.dumps({
    "updated_at": summary["updated_at"],
    "symbol_count": summary["symbol_count"],
    "ready_count": summary["ready_count"],
    "blocked_count": summary["blocked_count"],
    "inspect_required_count": summary["inspect_required_count"],
    "not_ready_count": summary["not_ready_count"],
}, indent=2, ensure_ascii=False))

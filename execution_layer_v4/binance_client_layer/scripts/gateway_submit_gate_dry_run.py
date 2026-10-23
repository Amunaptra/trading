from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "binance_client_layer" / "runtime" / "gateway_symbol_settings_state.json"
OUT = ROOT / "binance_client_layer" / "runtime" / "gateway_submit_gate_dry_run.json"

state = json.loads(STATE.read_text())
symbols = state.get("symbols") or {}

tests = []

for sym in ["BTCUSDT", "XPLUSDT", "BLUAIUSDT", "ICPUSDT", "1000SHIBUSDT"]:
    row = symbols.get(sym)
    if not row:
        tests.append({
            "symbol": sym,
            "entry_allowed": False,
            "reason": "gateway_symbol_settings_missing",
            "row": None,
        })
        continue

    status = row.get("status")
    tests.append({
        "symbol": sym,
        "status": status,
        "entry_allowed": status == "READY",
        "reason": None if status == "READY" else row.get("reason"),
        "target_margin_type": row.get("target_margin_type"),
        "target_leverage": row.get("target_leverage"),
        "actual_margin_type": row.get("actual_margin_type"),
        "actual_leverage": row.get("actual_leverage"),
    })

out = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "state_file": str(STATE),
    "tests": tests,
    "summary": {
        "tested": len(tests),
        "allowed": sum(1 for x in tests if x.get("entry_allowed")),
        "blocked": sum(1 for x in tests if not x.get("entry_allowed")),
    },
}

OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
print(json.dumps(out, indent=2, ensure_ascii=False))

from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / "binance_client_layer" / "runtime" / "gateway_prepare_batch_result.json"
OUT = ROOT / "binance_client_layer" / "runtime" / "gateway_symbol_settings_blocklist.json"

batch = json.loads(BATCH.read_text()) if BATCH.exists() else {}

existing = {}
if OUT.exists():
    try:
        existing = json.loads(OUT.read_text()).get("symbols", {})
    except Exception:
        existing = {}

symbols = dict(existing)
added = []

for row in batch.get("results", []):
    sym = str(row.get("symbol") or "").upper()
    if not sym:
        continue

    reasons = []
    permanent = False

    for w in row.get("writes", []):
        data = w.get("data") if isinstance(w.get("data"), dict) else {}
        code = data.get("code")
        msg = str(data.get("msg") or "")
        action = w.get("action")

        if code == -1121:
            permanent = True
            reasons.append({
                "action": action,
                "code": code,
                "msg": msg,
                "class": w.get("response_class"),
                "reason": "invalid_symbol_for_gateway_write",
            })

        if code == -4028:
            permanent = True
            reasons.append({
                "action": action,
                "code": code,
                "msg": msg,
                "class": w.get("response_class"),
                "reason": "target_leverage_not_valid_for_symbol",
            })

    if permanent and sym not in symbols:
        added.append(sym)

    if permanent:
        symbols[sym] = {
            "symbol": sym,
            "blocked_at": datetime.now(timezone.utc).isoformat(),
            "blocked_reason": "permanent_symbol_settings_prepare_error",
            "entry_allowed": False,
            "retry_in_batch": False,
            "reasons": reasons,
            "last_after": row.get("after"),
        }

out = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "version": "gateway_symbol_settings_blocklist_v1",
    "symbols": symbols,
}

OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")

print("blocked_count =", len(symbols))
print("new_added =", added)
for sym, row in symbols.items():
    print(sym, "=>", [x.get("reason") for x in row.get("reasons", [])])

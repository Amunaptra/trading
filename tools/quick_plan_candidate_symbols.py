from __future__ import annotations

import json
from pathlib import Path

root = Path("/srv/ai-server/trading")
for rel in [
    "signal_layer/runtime/tradeable_plans.json",
    "signal_layer/runtime/trade_plans.json",
    "signal_layer/runtime/shadow_only_plans.json",
    "execution_layer_v4/runtime/execution_candidates.json",
    "execution_layer_v4/runtime/entry_submit_result.json",
]:
    p = root / rel
    d = json.loads(p.read_text(encoding="utf-8-sig"))
    if rel.endswith("entry_submit_result.json"):
        rows = (d.get("submissions") or []) + (d.get("skipped") or [])
    else:
        rows = d.get("plans") or d.get("tradeable_plans") or d.get("candidates") or []
    print("###", rel)
    print("updated_at", d.get("updated_at") or d.get("generated_at"))
    print("count", len(rows))
    for r in rows[:30]:
        src = r.get("source_plan") if isinstance(r.get("source_plan"), dict) else r
        print({
            "symbol": r.get("symbol") or src.get("symbol"),
            "engine": r.get("engine") or src.get("engine"),
            "tf": r.get("timeframe") or src.get("timeframe"),
            "side": r.get("side") or src.get("side"),
            "state": r.get("state") or src.get("state"),
            "reason": r.get("reason"),
            "submitted": r.get("submitted"),
            "source_created": src.get("source_signal_created_at") or src.get("created_at"),
        })

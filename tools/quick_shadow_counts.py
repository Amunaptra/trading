from __future__ import annotations

import json
from pathlib import Path

root = Path("/srv/ai-server/trading")
for rel in ["signal_layer/runtime/shadow_summary.json", "signal_layer/runtime/shadow_positions.json"]:
    p = root / rel
    d = json.loads(p.read_text(encoding="utf-8-sig"))
    print("###", rel)
    print("keys", list(d)[:20])
    print("active_count", d.get("active_count"))
    active = d.get("active")
    print("active_type", type(active).__name__, "active_len", len(active) if hasattr(active, "__len__") else None)
    positions = d.get("positions")
    print("positions_type", type(positions).__name__, "positions_len", len(positions) if hasattr(positions, "__len__") else None)
    if isinstance(active, list) and active:
        print("first_active", {k: active[0].get(k) for k in ["symbol", "engine", "timeframe", "side", "status", "source_signal_created_at"]})
    if isinstance(positions, dict) and positions:
        first = next(iter(positions.values()))
        print("first_position", {k: first.get(k) for k in ["symbol", "engine", "timeframe", "side", "status", "source_signal_created_at"]})

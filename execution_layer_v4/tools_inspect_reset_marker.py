#!/usr/bin/env python3
from pathlib import Path

paths = [
    Path("/srv/ai-server/trading/execution_layer_v4/runtime/ui_reset_marker.json"),
    Path("/srv/ai-server/trading/execution_layer_v4/runtime/lifecycle_report.json"),
    Path("/srv/ai-server/trading/execution_layer_v4/runtime/profit_lock_mirror.json"),
    Path("/srv/ai-server/trading/execution_layer_v4/runtime/protect_position_result.json"),
    Path("/srv/ai-server/trading/execution_layer_v4/runtime/submit_result.json"),
]
for path in paths:
    print(path, "exists=", path.exists(), "size=", path.stat().st_size if path.exists() else None)
    if path.exists() and path.name == "ui_reset_marker.json":
        print(path.read_text(encoding="utf-8"))

app = Path("/srv/ai-server/trading/execution_layer_v4/ui/app.py").read_text(encoding="utf-8", errors="replace")
for needle in ["RESET_MARKER", "def active_reset_marker", "\"reset_marker\"", "\"lifecycle\""]:
    print("needle", needle, "found", needle in app)


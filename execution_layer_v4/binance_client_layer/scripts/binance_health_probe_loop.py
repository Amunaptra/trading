#!/usr/bin/env python3
import json
import subprocess
import time
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path("/srv/ai-server/trading/execution_layer_v4")
PROBE = ROOT / "binance_client_layer" / "scripts" / "binance_health_probe_once.py"
HEALTH = ROOT / "binance_client_layer" / "runtime" / "binance_client_health.json"
OUT = ROOT / "binance_client_layer" / "runtime" / "binance_client_loop_summary.json"

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def read_json(path):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return None

rows = []
rounds = 10
sleep_sec = 3

for i in range(rounds):
    started = now_iso()
    rc = subprocess.call([str(PROBE)])
    h = read_json(HEALTH) or {}

    tests = h.get("tests") if isinstance(h.get("tests"), list) else []
    compact = {
        "round": i + 1,
        "started_at": started,
        "return_code": rc,
        "status": h.get("status"),
        "error_class_counts": h.get("error_class_counts"),
        "capabilities": h.get("capabilities"),
        "tests": [
            {
                "name": t.get("name"),
                "ok": t.get("ok"),
                "http_status": t.get("http_status"),
                "elapsed_ms": t.get("elapsed_ms"),
                "error_class": t.get("error_class"),
                "body_sample": t.get("body_sample"),
            }
            for t in tests
        ],
    }
    rows.append(compact)
    print(json.dumps({
        "round": i + 1,
        "status": compact["status"],
        "error_class_counts": compact["error_class_counts"],
    }, ensure_ascii=False))

    if i < rounds - 1:
        time.sleep(sleep_sec)

status_counts = {}
endpoint_counts = {}

for row in rows:
    status_counts[row.get("status")] = status_counts.get(row.get("status"), 0) + 1
    for t in row.get("tests", []):
        key = f"{t.get('name')}|{t.get('error_class')}"
        endpoint_counts[key] = endpoint_counts.get(key, 0) + 1

summary = {
    "updated_at": now_iso(),
    "version": "v4_binance_client_layer_loop_summary_v1",
    "write_to_exchange": False,
    "write_to_v4_core_state": False,
    "rounds": rounds,
    "sleep_sec": sleep_sec,
    "status_counts": status_counts,
    "endpoint_error_class_counts": endpoint_counts,
    "rows": rows,
}

OUT.write_text(json.dumps(summary, indent=2, ensure_ascii=False))
print()
print("WROTE:", OUT)

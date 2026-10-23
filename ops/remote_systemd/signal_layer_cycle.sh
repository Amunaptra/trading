#!/usr/bin/env bash
set -euo pipefail

cd /srv/ai-server/trading/signal_layer

set +e
./.venv/bin/python - <<'PY'
import json
import math
import time
from pathlib import Path

status_path = Path("runtime/signal_layer_cycle_guard.json")
root = Path("/srv/ai-server/trading")
collector_status_path = root / "ws_collector/runtime/ws_collector_status.json"
market_snapshot_path = root / "ws_collector/runtime/market_cache_snapshot.json"
now = time.time()
status = {
    "schema_version": "signal_layer_cycle_guard_v2",
    "checked_at": now,
    "action": "allow",
    "reason": "collector_ready",
    "source": "runtime_files",
    "collector_status_path": str(collector_status_path),
    "market_snapshot_path": str(market_snapshot_path),
}

try:
    collector = json.loads(collector_status_path.read_text(encoding="utf-8"))
    snapshot = json.loads(market_snapshot_path.read_text(encoding="utf-8"))
except Exception as exc:
    status.update({"action": "skip", "reason": "collector_status_unavailable", "error": str(exc)})
    status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[signal-layer-guard] skip reason={status['reason']} error={status.get('error')}")
    raise SystemExit(42)

def as_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default

def as_float(value, default=999.0):
    try:
        out = float(value)
    except Exception:
        return default
    if not math.isfinite(out):
        return default
    return out

collector_cache = collector.get("cache_size") if isinstance(collector.get("cache_size"), dict) else {}
snapshot_cache = snapshot.get("cache_size") if isinstance(snapshot.get("cache_size"), dict) else {}

symbols_count = as_int(max(as_int(collector.get("symbols_count")), as_int(snapshot.get("symbols_count"))))
uptime_seconds = as_float(collector.get("uptime_seconds"), 0.0)
series_count = as_int(max(as_int(collector_cache.get("series")), as_int(snapshot_cache.get("series"))))
bars_count = as_int(max(as_int(collector_cache.get("bars")), as_int(snapshot_cache.get("bars"))))
msg_age = as_float(collector.get("last_message_age_seconds"))
quote_age = as_float(collector.get("quote_last_message_age_seconds"))
status_age = now - collector_status_path.stat().st_mtime
snapshot_age = now - market_snapshot_path.stat().st_mtime

status.update({
    "symbols_count": symbols_count,
    "uptime_seconds": round(uptime_seconds, 3),
    "series_count": series_count,
    "bars_count": bars_count,
    "last_message_age_seconds": round(msg_age, 3),
    "quote_last_message_age_seconds": round(quote_age, 3),
    "collector_status_file_age_seconds": round(status_age, 3),
    "market_snapshot_file_age_seconds": round(snapshot_age, 3),
    "min_symbols": 80,
    "min_series": 320,
    "min_bars": 24000,
    "min_uptime_seconds": 90,
    "max_message_age_seconds": 10,
    "max_quote_age_seconds": 10,
    "max_status_file_age_seconds": 15,
    "max_snapshot_file_age_seconds": 20,
})

coverage_ready = (
    symbols_count >= status["min_symbols"]
    and series_count >= status["min_series"]
    and bars_count >= status["min_bars"]
)

warmup_required = not coverage_ready
status["warmup_bypassed_by_cache_coverage"] = coverage_ready
status["warmup_required"] = warmup_required

checks = [
    (symbols_count >= status["min_symbols"], "collector_symbols_below_floor"),
    (series_count >= status["min_series"], "collector_series_below_floor"),
    (bars_count >= status["min_bars"], "collector_bars_below_floor"),
    ((uptime_seconds >= status["min_uptime_seconds"]) or coverage_ready, "collector_warmup_not_complete"),
    (msg_age <= status["max_message_age_seconds"], "collector_message_stale"),
    (quote_age <= status["max_quote_age_seconds"], "collector_quote_stale"),
    (status_age <= status["max_status_file_age_seconds"], "collector_status_file_stale"),
    (snapshot_age <= status["max_snapshot_file_age_seconds"], "market_snapshot_file_stale"),
]
failed = [reason for ok, reason in checks if not ok]
if failed:
    status.update({"action": "skip", "reason": "collector_not_ready", "failed_checks": failed})
    status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        "[signal-layer-guard] skip reason=collector_not_ready "
        f"symbols={symbols_count} series={series_count} bars={bars_count} "
        f"uptime={uptime_seconds:.1f}s msg_age={msg_age:.3f}s quote_age={quote_age:.3f}s "
        f"status_age={status_age:.3f}s snapshot_age={snapshot_age:.3f}s failed={','.join(failed)}"
    )
    raise SystemExit(42)

status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
print(
    "[signal-layer-guard] allow "
    f"symbols={symbols_count} series={series_count} bars={bars_count} "
    f"uptime={uptime_seconds:.1f}s msg_age={msg_age:.3f}s quote_age={quote_age:.3f}s "
    f"status_age={status_age:.3f}s snapshot_age={snapshot_age:.3f}s"
)
PY
guard_status=$?
set -e
if [ "$guard_status" -eq 42 ]; then
  exit 0
fi
if [ "$guard_status" -ne 0 ]; then
  exit "$guard_status"
fi

./.venv/bin/python - <<'PY'
import sys
import time
import urllib.request

deadline = time.time() + 20
last_error = None
while time.time() < deadline:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/ws-collector/status", timeout=3) as response:
            if int(getattr(response, "status", 200)) == 200:
                print("[signal-layer-preflight] collector_api_ready")
                raise SystemExit(0)
    except Exception as exc:
        last_error = str(exc)
        time.sleep(1)

print(f"[signal-layer-preflight] collector_api_unavailable error={last_error}")
raise SystemExit(43)
PY
preflight_status=$?
if [ "$preflight_status" -ne 0 ]; then
  exit "$preflight_status"
fi

./.venv/bin/python scripts/run_signal_layer.py --collector-url http://127.0.0.1:8000 --limit 100 --once
./.venv/bin/python scripts/run_forecast_layer.py --collector-url http://127.0.0.1:8000 --symbols-limit 100 --once
./.venv/bin/python scripts/run_trade_policy.py --max-plans 20
./.venv/bin/python scripts/enrich_main_research_context.py --path runtime/tradeable_plans.json
./.venv/bin/python scripts/apply_main_research_policy_emulation.py --path runtime/tradeable_plans.json --policy-plan /srv/ai-server/trading/research_lab/reports/shadow_policy_emulation_plan.json --cross-scope btc_context_x_flow_state_v2
./.venv/bin/python scripts/sanitize_tradeable_plans.py
./.venv/bin/python scripts/enrich_continuation_score.py
./.venv/bin/python scripts/apply_main_continuation_policy_emulation.py --path runtime/tradeable_plans.json --policy-plan /srv/ai-server/trading/research_lab/reports/shadow_policy_emulation_plan.json
./.venv/bin/python scripts/run_shadow_tracker.py --once
date -Is > runtime/signal_tradeable_ready_at.txt
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/build_execution_candidates.py
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/build_execution_intents.py
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/build_execution_decisions.py
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/build_execution_entry_drift_observe_summary.py
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/build_execution_observe_summary.py
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/build_paper_order_preflight.py
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/build_paper_order_requests.py
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/build_paper_position_candidates.py
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/build_paper_open_simulation.py
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/update_paper_position_ledger.py
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/build_paper_lifecycle_evaluation.py
# disabled_legacy_execution_layer_v3_migration: /usr/bin/python3 /srv/ai-server/trading/execution_layer/scripts/apply_paper_lifecycle_mutations.py
./.venv/bin/python scripts/run_performance_report.py

#!/usr/bin/env bash
set -u

ROOT="/srv/ai-server/trading/execution_layer_v4"
LOCK="/tmp/execution-layer-v4-telemetry-sync.lock"
cd "$ROOT" || exit 1

(
  flock -n 8 || {
    echo "=== v4 telemetry skipped locked $(date --iso-8601=seconds) ==="
    exit 0
  }
  echo "=== v4 telemetry started $(date --iso-8601=seconds) ==="
  START=$(date +%s%3N)
  timeout 45s python3 sync_recent_fills_once.py || echo "sync_recent_fills_once.py timeout_or_failed status=$?"
  END=$(date +%s%3N)
  echo "--- STEP_DONE sync_recent_fills_once.py ms=$((END-START)) $(date --iso-8601=ns) ---"
  timeout 25s python3 telemetry_audit_once.py || echo "telemetry_audit_once.py timeout_or_failed status=$?"
  # Cold GET only, own single-flight + 5min throttle. Never holds fd9 or delays closes.
  (cd "$ROOT/.." && timeout 20s python3 -m tools.refresh_successor_funding) || echo "refresh_successor_funding timeout_or_failed status=$?"
  echo "=== v4 telemetry done $(date --iso-8601=seconds) ==="
) 8>"$LOCK"

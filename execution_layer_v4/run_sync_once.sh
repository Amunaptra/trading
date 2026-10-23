#!/usr/bin/env bash
set -u

ROOT="/srv/ai-server/trading/execution_layer_v4"
LOG_DIR="$ROOT/logs"
LOCK="/tmp/execution-layer-v4-sync.lock"
SYNC_ACTIVITY="$ROOT/runtime/sync_activity.json"
mkdir -p "$LOG_DIR"
cd "$ROOT" || exit 1

# Scheduling hint captured BEFORE projection: a close committed while this
# cycle reads trades must not wait through the outer service's 30s sleep.
WAKE_BASELINE=$(python3 - "$ROOT/runtime/successor_reservations_v2.sqlite3" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
try:
    if p.is_symlink(): raise ValueError('symlink')
    s=p.stat();print(json.dumps([s.st_mtime_ns,s.st_size,s.st_ino]))
except (OSError,ValueError):print('null')
PY
)

write_sync_activity() {
  local stage="$1"
  local note="${2:-}"
  python3 - "$SYNC_ACTIVITY" "$stage" "$note" <<'PY'
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

path = Path(sys.argv[1])
stage = sys.argv[2]
note = sys.argv[3]
payload = {
    "version": "execution_v4_sync_activity_v1",
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "stage": stage,
    "note": note,
}
path.parent.mkdir(parents=True, exist_ok=True)
tmp = path.with_suffix(".tmp")
tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
tmp.replace(path)
PY
}

(
  if [ "${1:-}" = "--event-trigger" ]; then
    flock -w 3 9
  else
    flock -n 9
  fi || {
    write_sync_activity "skipped_locked" "sync_lock_busy"
    echo "=== v4 sync skipped locked $(date --iso-8601=seconds) ===" >> "$LOG_DIR/sync.log"
    # Tell the bounded wake watcher this event has NOT been consumed.
    if [ "${1:-}" = "--event-trigger" ]; then exit 75; fi
    exit 0
  }
  {
    write_sync_activity "started" "sync_cycle_started"
    echo "=== v4 sync $(date --iso-8601=seconds) ==="
    # Closed projection reads authenticated trades directly; it does not depend
    # on recent_fills. Publish closes/DB before the broader fill telemetry.
    SYNC_CLOSED_START=$(date +%s%3N)
    timeout 70s python3 sync_closed_trades_once.py --active-owner-first || echo "sync_closed_trades_once.py timeout_or_failed status=$?"
    SYNC_CLOSED_END=$(date +%s%3N)
    echo "--- STEP_DONE sync_closed_trades_once.py ms=$((SYNC_CLOSED_END-SYNC_CLOSED_START)) $(date --iso-8601=ns) ---"

    CLOSED_DB_START=$(date +%s%3N)
    timeout 45s python3 materialize_closed_trades_duckdb.py \
      || echo "materialize_closed_trades_duckdb.py timeout_or_failed status=$?"
    CLOSED_DB_END=$(date +%s%3N)
    echo "--- STEP_DONE materialize_closed_trades_duckdb.py ms=$((CLOSED_DB_END-CLOSED_DB_START)) $(date --iso-8601=ns) ---"

    # Noncritical history/audit has a separate single-flight lock. Explicitly
    # close fd9: a background child must NEVER retain the financial sync lock.
    # All standard descriptors are detached, so the scheduler does not wait for
    # slow history reads. The existing outer cadence is deliberately unchanged.
    bash ./run_sync_telemetry_once.sh 9>&- </dev/null >> "$LOG_DIR/sync_telemetry.log" 2>&1 &
    echo "--- TELEMETRY_DISPATCHED pid=$! $(date --iso-8601=ns) ---"
    write_sync_activity "done" "critical_sync_completed_telemetry_independent"
    echo "=== v4 sync done $(date --iso-8601=seconds) ==="
    if [ "${1:-}" != "--event-trigger" ]; then
      # Bounded watcher only, detached from fd9 and stdio. It neither replaces
      # the outer scheduler nor creates a second financial write owner.
      python3 wake_closed_sync_once.py --root "$ROOT" --baseline "$WAKE_BASELINE" \
        9>&- </dev/null >> "$LOG_DIR/close_wake.log" 2>&1 &
      echo "--- CLOSE_WAKE_DISPATCHED pid=$! $(date --iso-8601=ns) ---"
    fi
  } >> "$LOG_DIR/sync.log" 2>&1
) 9>"$LOCK"

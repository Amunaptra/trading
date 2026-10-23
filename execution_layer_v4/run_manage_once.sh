#!/usr/bin/env bash
set -u

ROOT="/srv/ai-server/trading/execution_layer_v4"
LOG_DIR="$ROOT/logs"
LOCK="/tmp/execution-layer-v4-write.lock"
PENDING="$ROOT/runtime/signal_ready_pending.flag"
mkdir -p "$LOG_DIR"
cd "$ROOT" || exit 1

# Keep the operator UI's exchange view fresh independently from this slower
# execution/protection cycle.  The loop is read-only and singleton-protected;
# repeated manager cycles only make a failed non-blocking start attempt.
nohup "$ROOT/run_exchange_ui_sync_loop.sh" >/dev/null 2>&1 &
# Singleton inside the SAME container/lock namespace, restarted by this
# established manager entrypoint. No new App or independent write namespace.
nohup bash -c 'cd /srv/ai-server/trading && exec python3 -m execution_layer_v4.successor_demo_consumer_v2 --root /srv/ai-server/trading' \
  >> "$LOG_DIR/successor_demo_consumer_v2.log" 2>&1 &

# Lifecycle batches must not hold the exchange-write lock across the whole
# slow loop. Each established stage keeps the same lock; the 5m close +/-
# entry-window corridor is reserved for the fresh successor consumer. The
# Each stage starts only if its own timeout ends before the close corridor.
v4_stage() {
  local seconds="$1"
  local script="$2"
  (
    # A nonblocking probe can phase-lock with successor recovery forever.
    # Wait boundedly for its short read/verify section, then re-evaluate the
    # close corridor AFTER acquiring the same lock. Never queue across entry.
    flock -w 2 9 || exit 75
    phase=$(( $(date +%s) % 300 ))
    if [ "$phase" -lt 20 ] || [ "$((phase+seconds))" -ge 280 ]; then
      echo "v4_stage event=skip script=$script reason=close_corridor phase=$phase budget_seconds=$seconds"
      exit 75
    fi
    local started=$SECONDS
    echo "v4_stage event=start script=$script phase=$phase budget_seconds=$seconds"
    timeout "${seconds}s" python3 "$script"
    local status=$?
    echo "v4_stage event=done script=$script status=$status elapsed_seconds=$((SECONDS-started))"
    exit "$status"
  ) 9>"$LOCK"
}

{
  echo "=== v4 stage-locked manage $(date --iso-8601=seconds) ==="
  # Open-position safety/management precedes lower-priority cleanup work.
  # CPC V7 entry authority remains retired. Do not invoke its allocator here.
  # GETs have no exchange-write authority. Publish is short, shared-lock and
  # epoch checked inside this script; no long read blocks the fresh entry path.
  timeout 90s python3 lifecycle_reconcile_once.py --read-outside-write-lock
  lifecycle_status=$?
  if [ "$lifecycle_status" -eq 0 ]; then
    python3 - <<'PY'
import json
from pathlib import Path
state=json.loads(Path('runtime/lifecycle_reconcile.json').read_text(encoding='utf-8-sig'))
raise SystemExit(10 if state.get('state_write_skipped') else 0)
PY
    if [ "$?" -eq 0 ]; then
      v4_stage 60 protect_position_once.py || echo "protect skipped_or_failed=$?"
      timeout 90s python3 profit_lock_mirror_once.py --read-outside-write-lock || echo "profit_lock skipped_or_failed=$?"
    fi
  fi
  v4_stage 35 cancel_stale_entry_orders_once.py || echo "cancel_stale skipped_or_failed=$?"
  v4_stage 40 cancel_orphan_algo_orders_once.py || echo "cancel_orphan skipped_or_failed=$?"
  timeout 40s python3 telemetry_audit_once.py || echo "telemetry timeout_or_failed=$?"
  echo "=== v4 stage-locked manage done $(date --iso-8601=seconds) ==="
} >> "$LOG_DIR/manage.log" 2>&1

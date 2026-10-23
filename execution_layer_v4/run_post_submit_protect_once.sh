#!/usr/bin/env bash
set -u

ROOT="/srv/ai-server/trading/execution_layer_v4"
LOG_DIR="$ROOT/logs"
LOCK="/tmp/execution-layer-v4-post-submit-protect.lock"
WRITE_LOCK="/tmp/execution-layer-v4-write.lock"
PENDING="$ROOT/runtime/post_submit_protect_pending.flag"
RESULT="$ROOT/runtime/post_submit_protect_result.json"

mkdir -p "$LOG_DIR" "$ROOT/runtime"
cd "$ROOT" || exit 1

emit_chain_event() {
  local event="$1"
  local status="${2:-}"
  local ms="${3:-}"
  python3 - "$event" "$status" "$ms" <<'PY' >/dev/null 2>&1 || true
import sys
from execution_telemetry import emit_chain_event

event = sys.argv[1]
status = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != "" else None
ms = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "" else None
extra = {}
if status is not None:
    try:
        extra["status"] = int(status)
    except Exception:
        extra["status"] = status
if ms is not None:
    try:
        extra["duration_ms"] = int(ms)
    except Exception:
        extra["duration_ms"] = ms
emit_chain_event(event, source_file="run_post_submit_protect_once.sh", **extra)
PY
}

date --iso-8601=seconds > "$PENDING"
trap 'rm -f "$PENDING"' EXIT

(
  flock -n 9 || {
    echo "=== v4 post-submit protect skipped lock-busy $(date --iso-8601=seconds) ===" >> "$LOG_DIR/post_submit_protect.log"
    exit 0
  }

  flock -w 60 8 || {
    echo "=== v4 post-submit protect failed write-lock-timeout $(date --iso-8601=seconds) ===" >> "$LOG_DIR/post_submit_protect.log"
    emit_chain_event "post_submit_protect_write_lock_timeout"
    exit 0
  }

  {
    step_ts() { date +%s%3N; }
    t0=$(step_ts)
    echo "=== v4 post-submit protect $(date --iso-8601=seconds) ==="
    emit_chain_event "post_submit_protect_chain_started"

    echo "--- STEP_START lifecycle_reconcile_once.py post_submit_1 $(date --iso-8601=ns) ---"
    emit_chain_event "post_submit_lifecycle_started"
    t_lc1_start=$(step_ts)
    timeout 45s python3 lifecycle_reconcile_once.py
    lc1_status=$?
    t_lc1_end=$(step_ts)
    emit_chain_event "post_submit_lifecycle_finished" "$lc1_status" "$((t_lc1_end-t_lc1_start))"
    echo "--- STEP_DONE lifecycle_reconcile_once.py post_submit_1 status=${lc1_status} ms=$((t_lc1_end-t_lc1_start)) $(date --iso-8601=ns) ---"

    if [ "$lc1_status" -eq 0 ]; then
      echo "--- STEP_START protect_position_once.py post_submit_immediate $(date --iso-8601=ns) ---"
      emit_chain_event "post_submit_protect_started"
      t_pr_start=$(step_ts)
      timeout 35s python3 protect_position_once.py
      protect_status=$?
      t_pr_end=$(step_ts)
      emit_chain_event "post_submit_protect_finished" "$protect_status" "$((t_pr_end-t_pr_start))"
      echo "--- STEP_DONE protect_position_once.py post_submit_immediate status=${protect_status} ms=$((t_pr_end-t_pr_start)) $(date --iso-8601=ns) ---"

      echo "--- STEP_START lifecycle_reconcile_once.py post_protect_verify $(date --iso-8601=ns) ---"
      emit_chain_event "post_protect_lifecycle_started"
      t_lc2_start=$(step_ts)
      timeout 45s python3 lifecycle_reconcile_once.py
      lc2_status=$?
      t_lc2_end=$(step_ts)
      emit_chain_event "post_protect_lifecycle_finished" "$lc2_status" "$((t_lc2_end-t_lc2_start))"
      echo "--- STEP_DONE lifecycle_reconcile_once.py post_protect_verify status=${lc2_status} ms=$((t_lc2_end-t_lc2_start)) $(date --iso-8601=ns) ---"
    else
      protect_status=10
      lc2_status=10
      echo "--- STEP_SKIP protect_position_once.py reason=lifecycle_reconcile_failed status=${lc1_status} ---"
      echo "--- STEP_SKIP lifecycle_reconcile_once.py post_protect_verify reason=lifecycle_reconcile_failed status=${lc1_status} ---"
    fi

    echo "--- STEP_START gateway_emergency_stop_open_positions.py post_submit_safety $(date --iso-8601=ns) ---"
    emit_chain_event "emergency_step_started"
    ges_start=$(step_ts)
    timeout 45s python3 binance_client_layer/scripts/gateway_emergency_stop_open_positions.py
    ges_status=$?
    ges_end=$(step_ts)
    emit_chain_event "emergency_step_finished" "$ges_status" "$((ges_end-ges_start))"
    echo "--- STEP_DONE gateway_emergency_stop_open_positions.py status=${ges_status} ms=$((ges_end-ges_start)) $(date --iso-8601=ns) ---"

    t1=$(step_ts)
    python3 - "$lc1_status" "$protect_status" "$lc2_status" "$ges_status" "$((t1-t0))" <<'PY'
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

payload = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "action": "v4_post_submit_protect_once",
    "lifecycle_status": int(sys.argv[1]),
    "protect_status": int(sys.argv[2]),
    "verify_status": int(sys.argv[3]),
    "emergency_status": int(sys.argv[4]),
    "duration_ms": int(sys.argv[5]),
}
payload["ok"] = (
    payload["lifecycle_status"] == 0
    and payload["protect_status"] in (0, 2)
    and payload["verify_status"] == 0
    and payload["emergency_status"] == 0
)
Path("runtime/post_submit_protect_result.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print(json.dumps(payload, ensure_ascii=False))
PY
    result_status=$?
    emit_chain_event "post_submit_protect_chain_finished" "$result_status" "$((t1-t0))"
    echo "=== v4 post-submit protect done $(date --iso-8601=seconds) lifecycle_status=${lc1_status} protect_status=${protect_status} verify_status=${lc2_status} emergency_status=${ges_status} total_ms=$((t1-t0)) ==="
  } >> "$LOG_DIR/post_submit_protect.log" 2>&1
) 9>"$LOCK" 8>"$WRITE_LOCK"

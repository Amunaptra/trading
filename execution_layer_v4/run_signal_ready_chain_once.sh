#!/usr/bin/env bash
if [[ "${V4_LEGACY_SIGNAL_CHAIN_OPERATOR_APPROVED:-false}" != "true" ]]; then
  printf '%s\n' "RETIRED_BY_ARCHITECTURE: legacy signal-ready decision/submit chain is disabled; no strategy alpha lane is currently installed." >&2
  exit 78
fi

set -u

ROOT="/srv/ai-server/trading/execution_layer_v4"
TRIGGER_SOURCE="${V4_TRIGGER_SOURCE:-legacy}"
LOG_DIR="$ROOT/logs"
LOCK="/tmp/execution-layer-v4-entry-hot-path.lock"
WRITE_LOCK="/tmp/execution-layer-v4-write.lock"
PENDING="$ROOT/runtime/signal_ready_pending.flag"

mkdir -p "$LOG_DIR"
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
emit_chain_event(event, source_file="run_signal_ready_chain_once.sh", **extra)
PY
}

mkdir -p "$ROOT/runtime"
date --iso-8601=seconds > "$PENDING"
trap 'rm -f "$PENDING"' EXIT

(
  flock -w 10 9 || {
    echo "=== v4 signal-ready ENTRY-HOT-PATH failed lock-timeout $(date --iso-8601=seconds) ===" >> "$LOG_DIR/signal_ready_chain.log"
    exit 0
  }

  {
    step_ts() { date +%s%3N; }

    echo "=== v4 signal-ready ENTRY-HOT-PATH trigger=${TRIGGER_SOURCE} $(date --iso-8601=seconds) ==="
    emit_chain_event "chain_script_started"

    t0=$(step_ts)

    echo "--- STEP_START fast_exchange_snapshot_once.py background $(date --iso-8601=ns) ---"
    emit_chain_event "fast_exchange_snapshot_started"
    python3 fast_exchange_snapshot_once.py > /tmp/v4_fast_exchange_snapshot.out 2>/tmp/v4_fast_exchange_snapshot.err &
    snapshot_pid=$!

    if [ "$TRIGGER_SOURCE" = "strategy" ]; then
      MIRROR_STATUS=0
      LLM_MIRROR_STATUS=0
      echo "--- STEP_SKIP mirror_queue_builders reason=strategy_source_contract $(date --iso-8601=ns) ---"
    else
      echo "--- STEP_START build_shadow_v4_mirror_queue_once.py $(date --iso-8601=ns) ---"
      emit_chain_event "shadow_v4_mirror_queue_started"
      MIRROR_START=$(date +%s%3N)
      timeout 5s python3 build_shadow_v4_mirror_queue_once.py >/tmp/v4_shadow_v4_mirror_queue.out 2>/tmp/v4_shadow_v4_mirror_queue.err
      MIRROR_STATUS=$?
      MIRROR_END=$(date +%s%3N)
      emit_chain_event "shadow_v4_mirror_queue_finished" "$MIRROR_STATUS" "$((MIRROR_END-MIRROR_START))"
      echo "--- STEP_DONE build_shadow_v4_mirror_queue_once.py status=${MIRROR_STATUS} ms=$((MIRROR_END-MIRROR_START)) $(date --iso-8601=ns) ---"

      echo "--- STEP_START build_llm_v4_mirror_queue_once.py $(date --iso-8601=ns) ---"
      emit_chain_event "llm_v4_mirror_queue_started"
      LLM_MIRROR_START=$(date +%s%3N)
      timeout 5s python3 build_llm_v4_mirror_queue_once.py >/tmp/v4_llm_v4_mirror_queue.out 2>/tmp/v4_llm_v4_mirror_queue.err
      LLM_MIRROR_STATUS=$?
      LLM_MIRROR_END=$(date +%s%3N)
      emit_chain_event "llm_v4_mirror_queue_finished" "$LLM_MIRROR_STATUS" "$((LLM_MIRROR_END-LLM_MIRROR_START))"
      echo "--- STEP_DONE build_llm_v4_mirror_queue_once.py status=${LLM_MIRROR_STATUS} ms=$((LLM_MIRROR_END-LLM_MIRROR_START)) $(date --iso-8601=ns) ---"
    fi

    echo "--- STEP_START run_decision_once.py $(date --iso-8601=ns) ---"
    emit_chain_event "decision_started"
    python3 run_decision_once.py
    decision_status=$?
    t1=$(step_ts)
    emit_chain_event "decision_finished" "$decision_status" "$((t1-t0))"
    echo "--- STEP_DONE run_decision_once.py status=${decision_status} ms=$((t1-t0)) $(date --iso-8601=ns) ---"

    echo "--- STEP_START gateway_prepare_current_candidates.py $(date --iso-8601=ns) ---"
    emit_chain_event "gateway_prepare_started"
    GP_START=$(date +%s%3N)
    timeout 60s python3 binance_client_layer/scripts/gateway_prepare_current_candidates.py
    GP_STATUS=$?
    GP_END=$(date +%s%3N)
    emit_chain_event "gateway_prepare_finished" "$GP_STATUS" "$((GP_END-GP_START))"
    echo "--- STEP_DONE gateway_prepare_current_candidates.py status=${GP_STATUS} ms=$((GP_END-GP_START)) $(date --iso-8601=ns) ---"

    snapshot_wait_start=$(step_ts)
    wait "$snapshot_pid"
    snapshot_status=$?
    snapshot_wait_end=$(step_ts)
    emit_chain_event "fast_exchange_snapshot_finished" "$snapshot_status" "$((snapshot_wait_end-snapshot_wait_start))"
    echo "--- STEP_DONE fast_exchange_snapshot_once.py status=${snapshot_status} wait_ms=$((snapshot_wait_end-snapshot_wait_start)) $(date --iso-8601=ns) ---"

    echo "--- STEP_START submit_entry_once.py $(date --iso-8601=ns) ---"
    emit_chain_event "submit_step_started"
    submit_step_start=$(step_ts)
    timeout 60s python3 submit_entry_once.py
    submit_status=$?
    t2=$(step_ts)
    emit_chain_event "submit_step_finished" "$submit_status" "$((t2-submit_step_start))"
    echo "--- STEP_DONE submit_entry_once.py status=${submit_status} ms=$((t2-submit_step_start)) $(date --iso-8601=ns) ---"

      echo "--- STEP_CHECK post_submit_immediate_protect_gate $(date --iso-8601=ns) ---"
      python3 - <<'PY_GATE'
import json
from pathlib import Path

p = Path("runtime/entry_submit_result.json")
try:
    d = json.loads(p.read_text(encoding="utf-8-sig"))
except Exception:
    raise SystemExit(2)

if d.get("protection_required") is True:
    raise SystemExit(0)
if "protection_required" not in d and d.get("submitted") is True:
    raise SystemExit(0)

raise SystemExit(1)
PY_GATE
      post_submit_gate=$?

      if [ "$post_submit_gate" -eq 0 ]; then
        echo "--- STEP_START post_submit_protect_marker $(date --iso-8601=ns) ---"
        emit_chain_event "post_submit_protect_marker_started"
        marker_start=$(step_ts)
        python3 - <<'PY_MARKER'
import json
from datetime import datetime, timezone
from pathlib import Path

result_path = Path("runtime/entry_submit_result.json")
try:
    result = json.loads(result_path.read_text(encoding="utf-8-sig"))
except Exception:
    result = {}

payload = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "source": "run_signal_ready_chain_once.sh",
    "entry_submit_updated_at": result.get("updated_at"),
    "submitted_count": result.get("submitted_count"),
    "candidate_count": result.get("candidate_count"),
    "symbols": [
        row.get("symbol")
        for row in (result.get("submissions") or [])
        if isinstance(row, dict) and row.get("symbol")
    ],
}
Path("runtime/post_submit_protect_request.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
PY_MARKER
        marker_status=$?
        marker_end=$(step_ts)
        emit_chain_event "post_submit_protect_marker_finished" "$marker_status" "$((marker_end-marker_start))"
        echo "--- STEP_DONE post_submit_protect_marker status=${marker_status} ms=$((marker_end-marker_start)) $(date --iso-8601=ns) ---"

        echo "--- STEP_LOCK post_submit_write_lock $(date --iso-8601=ns) ---"
        if flock -w 5 8; then
          inline_lock_status=0
          echo "--- STEP_LOCK_OK post_submit_write_lock $(date --iso-8601=ns) ---"

          echo "--- STEP_START lifecycle_reconcile_once.py inline_post_submit $(date --iso-8601=ns) ---"
          emit_chain_event "inline_post_submit_lifecycle_started"
          t_inline_lc_start=$(step_ts)
          timeout 20s python3 lifecycle_reconcile_once.py
          inline_lc_status=$?
          t_inline_lc_end=$(step_ts)
          emit_chain_event "inline_post_submit_lifecycle_finished" "$inline_lc_status" "$((t_inline_lc_end-t_inline_lc_start))"
          echo "--- STEP_DONE lifecycle_reconcile_once.py inline_post_submit status=${inline_lc_status} ms=$((t_inline_lc_end-t_inline_lc_start)) $(date --iso-8601=ns) ---"

          if [ "$inline_lc_status" -eq 0 ]; then
            echo "--- STEP_START protect_position_once.py inline_post_submit $(date --iso-8601=ns) ---"
            emit_chain_event "inline_post_submit_protect_started"
            t_inline_pr_start=$(step_ts)
            timeout 20s python3 protect_position_once.py
            inline_pr_status=$?
            t_inline_pr_end=$(step_ts)
            emit_chain_event "inline_post_submit_protect_finished" "$inline_pr_status" "$((t_inline_pr_end-t_inline_pr_start))"
            echo "--- STEP_DONE protect_position_once.py inline_post_submit status=${inline_pr_status} ms=$((t_inline_pr_end-t_inline_pr_start)) $(date --iso-8601=ns) ---"
          else
            inline_pr_status=10
            emit_chain_event "inline_post_submit_protect_skipped" "$inline_lc_status"
            echo "--- STEP_SKIP protect_position_once.py inline_post_submit reason=lifecycle_reconcile_failed status=${inline_lc_status} ---"
          fi

          t_inline_done=$(step_ts)
          python3 - "$inline_lc_status" "$inline_pr_status" "$((t_inline_done-marker_end))" <<'PY_INLINE'
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

payload = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "action": "v4_inline_post_submit_protect",
    "mode": "signal_ready_hot_path",
    "lifecycle_status": int(sys.argv[1]),
    "protect_status": int(sys.argv[2]),
    "duration_ms": int(sys.argv[3]),
}
payload["ok"] = payload["lifecycle_status"] == 0 and payload["protect_status"] in (0, 2)
Path("runtime/post_submit_protect_result.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print(json.dumps(payload, ensure_ascii=False))
PY_INLINE
          inline_result_status=$?
          emit_chain_event "inline_post_submit_protect_result_written" "$inline_result_status"
        else
          inline_lock_status=1
          inline_lc_status=11
          inline_pr_status=11
          emit_chain_event "inline_post_submit_write_lock_timeout"
          echo "--- STEP_LOCK_TIMEOUT post_submit_write_lock fallback_async_marker $(date --iso-8601=ns) ---"
          python3 - <<'PY_FALLBACK'
import json
from pathlib import Path

request_path = Path("runtime/post_submit_protect_request.json")
try:
    payload = json.loads(request_path.read_text(encoding="utf-8"))
except Exception:
    payload = {}
updated_at = payload.get("updated_at")
if updated_at:
    Path("runtime/post_submit_protect_ready_at.txt").write_text(updated_at + "\n", encoding="utf-8")
PY_FALLBACK
        fi
      else
        emit_chain_event "post_submit_protect_skipped" "$post_submit_gate"
        echo "--- STEP_SKIP immediate_post_submit_protect reason=no_submitted_entry gate_status=${post_submit_gate} ---"
        emit_chain_event "emergency_step_skipped" "0"
        echo "--- STEP_SKIP gateway_emergency_stop_open_positions.py reason=no_submitted_entry_manage_timer_handles_existing_positions ---"
      fi

      echo "--- STEP_SKIP profit_lock_mirror_once.py reason=manage_timer_handles_profit_lock ---"
      echo "--- STEP_SKIP telemetry_audit_once.py reason=manage_timer_handles_telemetry ---"

      echo "--- STEP_START build_decision_flow_snapshot_once.py diagnostic $(date --iso-8601=ns) ---"
      emit_chain_event "decision_flow_snapshot_started"
      t_df_start=$(step_ts)
      timeout 15s python3 build_decision_flow_snapshot_once.py >/tmp/v4_decision_flow_snapshot.out 2>/tmp/v4_decision_flow_snapshot.err
      df_status=$?
      t_df_end=$(step_ts)
      emit_chain_event "decision_flow_snapshot_finished" "$df_status" "$((t_df_end-t_df_start))"
      echo "--- STEP_DONE build_decision_flow_snapshot_once.py status=${df_status} ms=$((t_df_end-t_df_start)) $(date --iso-8601=ns) ---"

      t3=$(step_ts)
      emit_chain_event "chain_script_finished" "0" "$((t3-t0))"
      echo "=== v4 signal-ready ENTRY-HOT-PATH done $(date --iso-8601=seconds) decision_status=${decision_status} submit_status=${submit_status} protect_gate=${post_submit_gate} total_ms=$((t3-t0)) ==="
  } >> "$LOG_DIR/signal_ready_chain.log" 2>&1
) 9>"$LOCK" 8>"$WRITE_LOCK"

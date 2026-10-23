#!/usr/bin/env bash
set -u

ROOT="/srv/ai-server/trading/execution_layer_v4"
LOCK="/tmp/execution-layer-v4-exchange-ui-sync.lock"
LOG="$ROOT/logs/exchange_ui_sync.log"
INTERVAL_SECONDS="${V4_EXCHANGE_UI_SYNC_INTERVAL_SECONDS:-5}"

mkdir -p "$ROOT/logs"
cd "$ROOT" || exit 1

(
  flock -n 9 || exit 0
  while true; do
    timeout 8s python3 exchange_ui_snapshot_once.py >> "$LOG" 2>&1 \
      || echo "exchange_ui_snapshot_once.py timeout_or_failed status=$? at=$(date --iso-8601=seconds)" >> "$LOG"
    sleep "$INTERVAL_SECONDS"
  done
) 9>"$LOCK"

#!/usr/bin/env bash
set -uo pipefail

ROOT=/srv/ai-server/trading/execution_layer_v4
TRIGGER="$ROOT/runtime/post_submit_protect.trigger"
LAST_SIGNATURE=""

while true; do
  if [[ -e "$TRIGGER" ]]; then
    SIGNATURE="$(stat -c '%Y:%s:%i' "$TRIGGER" 2>/dev/null || true)"
    if [[ -n "$SIGNATURE" && "$SIGNATURE" != "$LAST_SIGNATURE" ]]; then
      LAST_SIGNATURE="$SIGNATURE"
      "$ROOT/run_post_submit_protect_once.sh" || true
    fi
  else
    LAST_SIGNATURE=""
  fi
  sleep 0.5
done


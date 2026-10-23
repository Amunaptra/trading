#!/usr/bin/env bash
set -u
set -o pipefail

ROOT="/srv/ai-server/trading"
RUNTIME="$ROOT/research_lab/runtime/public_shadow_impulse"
PYTHON="${PYTHON:-python3}"
mkdir -p "$RUNTIME/cache"
cd "$ROOT" || exit 1
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"

observer_status=0
"$PYTHON" research_lab/scripts/run_public_shadow_impulse_once.py \
  --registry strategy_layer/config/strategy_registry_v1.json \
  --output "$RUNTIME/latest.json" \
  --base-url https://fapi.binance.com \
  --concurrency 24 \
  --bar-limit 100 \
  --cache-dir "$RUNTIME/cache" \
  --event-log "$RUNTIME/events.jsonl" \
  --event-index "$RUNTIME/event_index.json" || observer_status=$?

lifecycle_status=0
"$PYTHON" research_lab/scripts/run_public_shadow_impulse_lifecycle_once.py \
  --events "$RUNTIME/events.jsonl" \
  --cache-dir "$RUNTIME/cache" \
  --output "$RUNTIME/paper_latest.json" \
  --closed-log "$RUNTIME/paper_closed.jsonl" \
  --closed-index "$RUNTIME/paper_closed_index.json" \
  --exclusion-log "$RUNTIME/paper_exclusions.jsonl" \
  --exclusion-index "$RUNTIME/paper_exclusion_index.json" \
  --availability-index "$RUNTIME/paper_availability_index.json" \
  --cost-contract docs/arch/contracts/CostModelV1.yaml \
  --base-url https://fapi.binance.com \
  --bar-limit 400 \
  --concurrency 8 || lifecycle_status=$?

echo "public_shadow_impulse_pipeline observer_status=$observer_status lifecycle_status=$lifecycle_status"
if [[ "$observer_status" -ne 0 || "$lifecycle_status" -ne 0 ]]; then
  exit 2
fi

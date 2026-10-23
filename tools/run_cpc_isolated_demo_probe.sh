#!/usr/bin/env bash
set -euo pipefail
# Temporary staging runner, never an automatic strategy execution service.
stage=/var/tmp/cpc-stage-20260913
live=/mnt/SlotEng/Project/trading
output=/var/tmp/cpc-demo-probe-20260913
paused=()
restore() {
  local failed=0
  for name in "${paused[@]}"; do
    docker unpause "$name" || failed=1
  done
  if ((failed)); then
    echo 'ERROR: one or more Trading writers require unpause verification' >&2
  fi
}
trap restore EXIT
mkdir -p "$output"
for name in ix-trading-v4-manager-1 ix-trading-v4-post-submit-protect-1 ix-trading-v4-symbol-settings-1 ix-trading-v4-position-margin-1; do
  test "$(docker inspect -f '{{.State.Running}} {{.State.Paused}}' "$name")" = 'true false'
done
for name in ix-trading-v4-manager-1 ix-trading-v4-post-submit-protect-1 ix-trading-v4-symbol-settings-1 ix-trading-v4-position-margin-1; do
  docker pause "$name"
  paused+=("$name")
done
docker run --rm --name cpc-demo-engineering-probe-20260913 \
  --network container:ix-trading-v4-manager-1 --memory 256m --cpus 1 \
  -v "$stage:/work:ro" -v "$live:/srv/ai-server/trading:ro" \
  -v "$output:/probe-output" -w /work \
  -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/work/execution_layer_v4 \
  trading-runtime:20260902 python tools/cpc_demo_chain_probe.py \
  --execute-demo-probe --settings /srv/ai-server/trading/execution_layer_v4/config/settings.json \
  --output-dir /probe-output --symbol ETHUSDT --side long --entry-band-bp 3 --wait-seconds 0

#!/usr/bin/env bash
set -u

ROOT="/srv/ai-server/trading"
PYTHON="/usr/bin/python3"
INDEXER="$ROOT/project_memory/scripts/build_project_memory_index.py"

sleep 20
for attempt in 1 2; do
  if "$PYTHON" "$INDEXER"; then
    exit 0
  fi
  if [ "$attempt" -lt 2 ]; then
    sleep 20
  fi
done
exit 1

# Phase 1 Discovery Report - Data Architecture Stabilization

Generated: 2026-06-05 03:55 +03
Scope: read-only discovery plus safe maintenance hardening. Trading/data production continues.

## Executive Summary

The immediate stability risk is not execution_layer_v4 runtime size. V4 files are currently small. The risk is signal_layer/data high-volume JSONL files, especially decisions.jsonl, remaining as ever-growing live files while also being used by diagnostics, backup, partition mirror, and in some cases V4 latest-cycle signal loading.

Current posture after this phase:

- No trading producer was stopped.
- No signal/execution data file was compacted or deleted.
- Partition mirror was made safer with a lock and configurable bounded budgets.
- Partition mirror catch-up was accelerated in systemd with low priority CPU/IO settings.
- Live compaction is explicitly blocked until decisions.jsonl partition mirror reaches 100% catch-up.

## Current File Sizes

- signal_layer/data/decisions.jsonl: ~31.05 GB
- signal_layer/data/trade_plans.jsonl: ~1.10 GB
- signal_layer/data/signals.jsonl: ~734.93 MB
- signal_layer/data/shadow_only_plans.jsonl: ~701.05 MB
- signal_layer/data/tradeable_plans.jsonl: ~411.88 MB
- signal_layer/data/shadow_events.jsonl: ~365.18 MB
- execution_layer_v4/runtime/order_intents.jsonl: ~11.92 MB
- execution_layer_v4/runtime/closed_trades.jsonl: ~2.66 MB
- execution_layer_v4/runtime/execution_quality_events.jsonl: ~4.04 MB

Disk is not the immediate bottleneck; logical data shape is.

## Producer Map

### signal_layer/services/signal_store.py

Produces:

- signal_layer/runtime/latest_signals.json via atomic write
- signal_layer/runtime/engine_status.json via atomic write
- signal_layer/data/signals.jsonl via append
- signal_layer/data/decisions.jsonl via append

Observation:

- Runtime latest files are correct hot-state pattern.
- decisions.jsonl and signals.jsonl are unbounded append logs.

### signal_layer/scripts/run_trade_policy.py

Produces:

- signal_layer/runtime/trade_plans.json via atomic write
- signal_layer/runtime/tradeable_plans.json via atomic write
- signal_layer/runtime/shadow_only_plans.json via atomic write
- signal_layer/data/trade_plans.jsonl via append
- signal_layer/data/tradeable_plans.jsonl via append
- signal_layer/data/shadow_only_plans.jsonl via append

Observation:

- Runtime plan files are correct hot-state pattern.
- Historical JSONL files should move toward partitioned history plus short hot window.

### signal_layer/services/shadow_tracker.py

Produces/uses:

- Reads signal_layer/runtime/tradeable_plans.json
- Writes signal_layer/runtime/shadow_positions.json
- Writes signal_layer/runtime/shadow_summary.json
- Appends signal_layer/data/shadow_events.jsonl
- Uses signal_layer/data/closed_positions_history.jsonl for shadow history

Observation:

- Shadow live state is already snapshot-based.
- shadow_events.jsonl is bounded enough now but should still rotate/partition.

### execution_layer_v4

Produces:

- runtime/order_intents.jsonl
- runtime/closed_trades.jsonl
- runtime/execution_quality_events.jsonl
- runtime/positions_state.json
- runtime/entry_submit_result.json
- runtime/protect_position_result.json
- reports/latest_lifecycle_reconcile.json

Observation:

- V4 files are currently small and not the source of the 30+ GB issue.
- V4 still benefits from bounded UI/API reads and partition mirror.

## Reader / Live Decision Map

### execution_layer_v4/run_decision_once.py

Current config:

- raw_signal_source: decisions_jsonl_latest_cycle
- signal_decisions_jsonl_path: /srv/ai-server/trading/signal_layer/data/decisions.jsonl
- decision_jsonl_tail_lines: unset, default in code is 5000

Behavior:

- V4 reads decisions.jsonl using a tail_lines implementation, not full-file read.
- It filters rows by current signal engine started_at and *_ready states.

Risk:

- Tail reading is far safer than full scan, but a 31 GB live file still creates operational risk for tail, backup, diagnostics, and accidental full reads.
- Better long-term input for V4 is a small hot runtime file for latest-cycle ready decisions, not the giant decisions.jsonl.

### execution_layer_v4/submit_entry_once.py

Uses:

- runtime/closed_trades.jsonl tail for cooldown/history checks
- signal_layer/runtime/shadow_positions.json for shadow context risk routing
- config/settings.json for engine controls, risk routers, admin settings

Risk:

- closed_trades is currently small; no immediate issue.
- Shadow context read is snapshot-based and acceptable.

### Research Lab

Uses:

- V4 closed/intents/quality JSONL for research room
- signal_layer runtime shadow summaries
- data_lake/jsonl_partitions for DuckDB smoke reports

Observation:

- Research is already partly moving toward partition/DuckDB.
- Heavy historical reports should continue moving away from direct source JSONL reads.

## Existing Partition Mirror

Script:

- maintenance/scripts/partition_jsonl_incremental.py

Output root:

- data_lake/jsonl_partitions

Sources mirrored:

- signal_layer/data/decisions.jsonl
- signal_layer/data/trade_plans.jsonl
- signal_layer/data/tradeable_plans.jsonl
- signal_layer/data/signals.jsonl
- signal_layer/data/shadow_only_plans.jsonl
- signal_layer/data/shadow_events.jsonl
- execution_layer_v4/runtime/order_intents.jsonl
- execution_layer_v4/runtime/execution_quality_events.jsonl
- execution_layer_v4/runtime/closed_trades.jsonl

Latest observed mirror state after Phase 1 hardening:

- decisions.jsonl: partial, ~61.83% mirrored, ~11.85 GB remaining
- closed_trades.jsonl: caught_up, 100%
- Other non-decisions files: near caught-up / caught-up in prior run

## Maintenance Hardening Applied

### partition_jsonl_incremental.py

Changed:

- Added non-blocking flock lock file:
  - maintenance/state/jsonl_partition_mirror.lock
- Added environment-controlled budgets:
  - JSONL_MIRROR_MAX_BYTES_PER_FILE
  - JSONL_MIRROR_MAX_TOTAL_BYTES
  - JSONL_MIRROR_MAX_SECONDS
- Fixed low-budget edge case so a source offset is not updated when no bytes were read because budget was already exhausted.

Why:

- Prevent concurrent timer/manual runs from corrupting offsets.
- Allow controlled decisions catch-up without changing source files.
- Avoid duplicate partition writes from state movement without actual read.

Backup:

- maintenance/scripts/partition_jsonl_incremental.py.bak_20260605_phase1_lock_budget

### systemd override

File:

- /home/ollama/.config/systemd/user/trading-jsonl-partition-mirror.service.d/override.conf

Settings:

- JSONL_MIRROR_MAX_BYTES_PER_FILE=268435456
- JSONL_MIRROR_MAX_TOTAL_BYTES=402653184
- JSONL_MIRROR_MAX_SECONDS=180
- Nice=10
- IOSchedulingClass=best-effort
- IOSchedulingPriority=7

Why:

- Increase decisions catch-up from 64 MB/run to 256 MB/run.
- Keep IO/CPU priority low so trading services continue.

## Safe Compaction Design

Compaction must not start until all conditions pass.

Preconditions:

1. Full backup exists and path is known.
2. partition mirror report says decisions.jsonl caught_up=true / offset >= source size.
3. data_lake/jsonl_partitions/signal_layer__data__decisions has date partitions for all expected days.
4. DuckDB smoke can query decisions partitions, or at minimum partition file counts and bytes are verified.
5. Current signal cycle writes runtime/latest_signals.json and runtime/engine_status.json normally.
6. V4 is confirmed reading latest-cycle decisions via tail or is switched to a bounded latest-cycle runtime source.

Compaction step when ready:

- Do not delete decisions history.
- Move original decisions.jsonl to an archive path or keep as .pre_compact_YYYYMMDD if disk allows.
- Create a new decisions.jsonl containing only a very small hot window, not 30 days.
- Preferred hot window candidates:
  - last current cycle rows only, or
  - last 2-6 hours, or
  - last 20k-50k lines maximum.
- Let signal_layer continue appending to the new small file.
- Run partition mirror after rotation and verify inode reset logic.
- Verify V4 signal-ready chain still sees current cycle rows.

Rollback:

- Stop only signal cycle briefly if needed.
- Move archived decisions.jsonl back to original path.
- Restore partition offset state backup if needed.

## Current Recommendation

Do not compact yet.

Next safe action is to monitor decisions mirror until it reaches 100%. With the new 256 MB/run catch-up and 10-minute timer, the remaining ~11.85 GB should take roughly 8 hours if the service continues normally.

Monitoring command:

python3 - <<'PY'
import json
from pathlib import Path
r=json.loads(Path('/srv/ai-server/trading/maintenance/reports/latest_jsonl_partition_mirror.json').read_text())
for row in r.get('rows', []):
    if 'decisions.jsonl' in row.get('source',''):
        size=row.get('size_bytes') or 0
        off=row.get('offset_after') or 0
        rem=max(0,size-off)
        print('updated_at', r.get('updated_at'))
        print('status', row.get('status'))
        print('pct', round(100*off/max(size,1), 2))
        print('remaining_gb', round(rem/1024/1024/1024, 2))
PY

## Phase 1 Status

- Discovery: COMPLETE
- Maintenance mirror lock/budget hardening: COMPLETE
- Decisions partition catch-up: IN_PROGRESS
- Live file compaction: BLOCKED until decisions mirror reaches 100%

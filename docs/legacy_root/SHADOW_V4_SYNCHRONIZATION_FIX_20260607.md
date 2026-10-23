# Shadow - V4 Synchronization Fix

Date: 2026-06-07

## Scope

This change addresses Shadow plans that were visible to the paper tracker but were
not processed by Execution V4 because the signal-ready chain exited while the
shared V4 write lock was busy.

It also adds a shared correlation identity and a persistent disposition event for
every signal-layer tradeable plan observed by V4.

## Proven Root Causes

1. The V4 signal-ready chain previously used non-blocking `flock -n`.
   It produced 79 `v4 signal-ready skipped write-lock-busy` events.
2. Shadow and V4 did not share a stable cross-layer correlation identity.
   Shadow generated `source_plan_hash`, while V4 order intents generated a
   different downstream `plan_hash`.
3. Shadow and V4 still have different acceptance contracts.
   After synchronization was fixed, a natural cycle showed:
   - signal source candle phase: about 311 seconds
   - V4 decision candle phase: about 325 seconds
   - source-to-V4 decision latency: about 14 seconds
   - V4 outcome: rejected because the 15m entry window is 180 seconds

This proves that the current remaining divergence is primarily policy/acceptance
alignment, not a five-minute V4 processing delay.

Historical `not_seen_in_v4` phase analysis:

- total not seen: 436
- within the configured timeframe entry window: 382
- phase expired: 54
- 15m within window / expired: 361 / 40
- 4h within window / expired: 21 / 14

Therefore, candle-phase expiry explains only a minority of the historical gap.
The previously proven lock-skip behavior and missing historical disposition
records remain the strongest explanations for the large unexplained portion.

## Changes

- Signal-ready waits up to 75 seconds for the V4 write lock.
- Manage cycles yield while `signal_ready_pending.flag` exists.
- Added `execution_identity_v1_signal_origin`.
- Identity basis:
  - symbol
  - engine
  - timeframe
  - side
  - source signal created timestamp
- Existing V4 order `plan_hash` and client order IDs were not changed.
- Added persistent:
  - `execution_layer_v4/runtime/tradeable_plan_disposition_events.jsonl`
  - `execution_layer_v4/runtime/latest_tradeable_plan_dispositions.json`
- Added disposition partition mirror and DuckDB views:
  - `lake.v4_tradeable_plan_dispositions_raw`
  - `lake.v4_tradeable_plan_dispositions_latest`
- Shadow positions, V4 decision events, order intents, and future V4 closed trades
  carry the shared execution identity.
- Shadow-to-V4 trace uses execution identity first and preserves the legacy
  time/entry matching fallback for older records.

## Verification

- Same PHAROS plan produced the exact same identity in Shadow and V4.
- Natural 11:20 +03 signal-ready cycle automatically generated dispositions.
- Signal-ready cycles from 10:40 through 11:25 +03 completed without a new
  `skipped write-lock-busy` or lock-timeout event.
- DuckDB build passed:
  - closed parity: true
  - disposition raw rows: 5
  - disposition latest rows: 5
- Signal-ready path, manage timer, sync timer, and shadow tracker remained active.

## Rollback

Remote backup:

`/srv/ai-server/trading/backups/execution_identity_disposition_20260607_111241/`

## Next Decision

Do not blindly remove the V4 phase gate.

Use the disposition dataset to compare Shadow outcomes for plans rejected only by
the V4 phase window. Then decide whether:

1. Shadow should follow the V4 180-second contract, or
2. V4 should use a wider timeframe-aware continuation window for plans that the
   signal layer explicitly marks tradeable.

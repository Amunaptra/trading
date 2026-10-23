# Hyperliquid Known-Gap Quarantine Plan V1

Date: 2026-08-29  
Status: `FROZEN_BEFORE_IMPLEMENTATION`  
Authority: `RESEARCH_ONLY_SOURCE_ELIGIBILITY`  
Runtime authority: `NONE`

## Decision

The failed canonical boundary gate remains valid historical evidence:
the imported mirror is not globally canonical because official, non-empty
blocks `676713999` and `676714000` are absent. That result does not require
discarding every independently verifiable hourly partition.

This plan introduces a narrower source-eligibility contract:

```text
global_canonical = false
blind_union_allowed = false
known_gap_synthesized = false
partition_canonical_eligible = true only after per-partition proof
```

The word `eligible` means eligible as a research input under this contract. It
does not mean that the full mirror is canonical, that a strategy has passed,
or that any live/demo execution is authorized.

## Selected source family

Only `node_fills_by_block_hourly_*.parquet` is selected. The overlapping
`batch_upto`, `fills_batch` and `universal` families remain diagnostic and are
not unioned into the selected source. The frozen metadata profile reports 256
hourly files, one row group per file, exact physical schema, no interval
overlap and one two-height gap.

## Known quarantine

The coarse raw quarantine is the complete hourly partition:

```text
partition: node_fills_by_block_hourly_20250727_11.parquet
raw UTC interval: [2025-07-27T11:00:00Z, 2025-07-27T12:00:00Z)
known absent heights: 676713999, 676714000
official block times: 2025-07-27T11:53:09.506Z, 2025-07-27T11:53:09.564Z
```

The full hour is quarantined rather than pretending that only two point
timestamps can affect derived event construction.

For an experiment whose candidate at time `t` reads `[t-lookback,
t+outcome_horizon]`, candidate times are excluded when that interval
intersects the raw quarantine. Therefore the deterministic candidate-time
exclusion is:

```text
[raw_start - outcome_horizon, raw_end + lookback]
```

Every experiment must freeze both durations before reading outcomes. A zero
duration manifest proves source eligibility only; it does not authorize an
outcome study.

## Per-partition proof

For every hourly file, the auditor must verify:

1. exact five-column physical schema;
2. row count and block extrema agree with the frozen metadata profile;
3. block numbers are strictly increasing and unique within the file;
4. block times are non-decreasing;
5. every `_src` value equals the hour encoded by the filename; and
6. adjacent file block ranges are contiguous, except for the exact frozen
   known gap.

Any unexpected gap, overlap, schema difference, source mismatch or content
ordering error fails closed. The affected partition is not eligible and the
condition is recorded; it is never silently repaired. The known quarantined
partition is not eligible even if all of its present rows pass structural
checks. The first partition has no preceding-boundary proof and is explicitly
labelled rather than silently assumed.

## Outputs and ownership

The only output is an atomic JSON eligibility manifest under
`research_lab/reports/`. It contains bounded observations and hashes, not the
raw event payload. Raw Parquet is immutable and remains cold-path data-lake
storage. The manifest is a research snapshot, not a live decision input.

```text
Collector owner/change: NONE / false
V4 owner/change: NONE / false
exchange/capital authority: NONE
future outcomes read: false
raw files rewritten: false
```

## Failure, rollback and observability

- A missing file or metadata mismatch produces a failed audit, not a partial
  success hidden as complete.
- Unknown boundary faults are named and quarantine affected partitions.
- Peak processing is bounded to the selected hourly family and streamed in
  batches; `events` is never read.
- Rollback is removal of the new auditor, tests, plan and report. No runtime or
  exchange rollback exists because those paths are untouched.
- Verification requires unit tests, a full selected-family scan, local/live
  SHA-256 parity, service-isolation evidence, changelog append, completed Nomic
  indexing and retrieval of the new signature.

Signature: HYPERLIQUID_KNOWN_GAP_QUARANTINE_PLAN_V1_FROZEN

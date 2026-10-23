# Hyperliquid Batch Source-Partition Audit Plan V1

Date: 2026-08-30  
Status: `FROZEN_BEFORE_IMPLEMENTATION`  
Authority: `RESEARCH_ONLY_SOURCE_INTEGRITY`  
Runtime authority: `NONE`

## Purpose

Determine whether the imported `batch_upto` Parquet family contains a verified,
continuous run of official hourly source partitions long enough for the frozen
forced-deleveraging event study. This audit does not read price/OI outcomes and
does not authorize a strategy, order or runtime change.

## Rejected shortcut

Parquet-file `min_block_number..max_block_number` intervals are not partition
coverage. A single file can concatenate non-adjacent source hours. The observed
file `batch_upto_20250728_20.lz4_1765105665.parquet`, for example, contains
source hours `02`, `18`, `19` and `20`; its footer interval therefore bridges
hours that the file does not contain. Greedy selection by footer interval is
forbidden.

## Frozen ownership key

The only logical partition key is the row-level `_src` value matching exactly:

```text
node_fills_by_block/hourly/YYYYMMDD/H.lz4
```

`H` is normalized to `00..23` only after strict parsing. File names, footer
min/max values and discovery order must not imply ownership.

## SourcePartitionRawIdentityV1

Every physical occurrence of one `_src` partition is sorted by `block_number`
and must satisfy:

- exact five-column schema;
- unique, strictly increasing block numbers after sorting;
- non-decreasing `block_time` after sorting;
- every `block_time` lies in the named source hour, allowing only the official
  two-second pre-hour boundary tolerance already used by the hourly audit;
- the raw identity stream hashes length-delimited
  `(block_number, block_time_ns, events_utf8)` tuples.

Different physical occurrences of the same `_src` are equivalent only when
row count, first/last block and raw identity SHA-256 are identical. No fuzzy or
economic normalization is permitted. Any mismatch is
`RAW_SOURCE_PARTITION_MISMATCH_REVIEW_REQUIRED` and fails the partition closed.

## Deterministic logical owner

For an equivalent source partition, the logical owner is the lexicographically
smallest physical Parquet basename. Other equal copies are diagnostic replicas,
not additional observations. This produces a duplicate-free manifest without
rewriting the USB corpus.

## Coverage and event-study gate

Eligible source hours are sorted in UTC. Consecutive hours form verified runs;
missing or conflicting hours split runs. The fill-readiness prerequisite passes
only if at least one uninterrupted run is at least 31 days (744 hours), which
covers the frozen 30-day prior-only trigger lookback plus 24-hour outcome
horizon. Passing this prerequisite does not pass the event study: point-in-time
Hyperliquid OI remains independently mandatory.

The known hourly-family gap is not silently repaired. Batch evidence begins
after that boundary and receives its own source-partition authority only.

## Resource and rollback boundary

- Read only the 681 metadata-listed `batch_upto` files, at most 70 GiB compressed.
- First inventory `_src`; then hash all selected-family occurrences once.
- Do not parse liquidation events or read future price/OI outcomes.
- Do not modify the USB corpus, Collector, V4, exchange state or capital.
- Output only a bounded JSON manifest and result document.
- Rollback is deletion of the new research-only code, tests and reports.

Signature: HYPERLIQUID_BATCH_SOURCE_PARTITION_AUDIT_PLAN_V1_FROZEN

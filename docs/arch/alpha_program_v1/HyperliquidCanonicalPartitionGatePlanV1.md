# Hyperliquid Canonical Partition Gate Plan V1

Date: 2026-08-27  
Status: `FROZEN_BEFORE_IMPLEMENTATION`  
Authority: `RESEARCH_ONLY_SOURCE_INTEGRITY`  
Runtime authority: `NONE`

## Purpose

Resolve the first fail-fast prerequisite for a canonical partition rule: the
two sequence heights between the preferred hourly files ending at block
`676713998` and beginning at block `676714001`.

This gate is intentionally evaluated before a corpus-wide overlap scan. If a
real, non-empty official block is absent from every local mirror family, no
deduplication rule can make the mirror complete. In that case the gate must
stop as `BLOCKED_SOURCE_INCOMPLETE` and must not spend resources scanning the
remaining 106 GB or open future-outcome/strategy work.

## Frozen files and window

Primary hourly files:

- `node_fills_by_block_hourly_20250727_11.parquet`
- `node_fills_by_block_hourly_20250727_12.parquet`

Supplement candidates selected from the frozen metadata profile are every
file whose exact footer interval can contain either disputed height:

- `fills_batch_1_1765101973.parquet`
- `universal_data_1765156809_1.parquet`
- `universal_data_1765156848_1.parquet`
- `universal_data_1765157757_1.parquet`
- `universal_data_1765157803_1.parquet`

`batch_upto` is not a candidate because its first block is `677363717`, after
the disputed window. No file whose footer interval can contain a disputed
height is excluded. The two hourly boundary files plus these five candidates
form the complete seven-file audit set selected from all 1,076 metadata rows.

All five candidates have the exact physical column contract
`local_time:string|block_time:string|block_number:int64|events:string|_src:string`.
The universal family's `SCHEMA_DIVERGENT_FAMILY_UNCLASSIFIED` status describes
its unresolved partition/provenance semantics, not a different physical
column schema. The auditor must recheck the exact five columns and their types
before reading and must not coerce a divergent file.

Audit window: block heights `676713995..676714003`.  
Disputed heights: `676713999` and `676714000`.

## BlockEnvelopeIdentityV1

Packaging fields `local_time` and `_src` are not part of event identity. For
each observed height, the exact identity payload is:

```text
block_number
block_time_ns
events parsed as JSON, preserving array order and numeric/string values
```

The identity is the canonical JSON SHA-256 of that payload. A height appearing
in multiple files is:

- `EXACT_DUPLICATE` when every identity hash is equal;
- `RAW_IDENTITY_MISMATCH_REVIEW_REQUIRED` when more than one identity hash
  exists;
- `PRIMARY_ONLY` or `SUPPLEMENT_ONLY` when seen on one side only;
- `MISSING_IN_ALL_METADATA_COVERING_FILES` when absent from all selected
  files.

No fuzzy timestamp, partial event-key or percentage-overlap match is allowed.
Decimal-like strings inside an event are intentionally not normalized in this
gate: this is a raw source-parity test, not an economic-equivalence test. A raw
hash mismatch is therefore never asserted to be a true economic conflict and
never auto-repaired; it is routed to explicit review as
`RAW_IDENTITY_MISMATCH_REVIEW_REQUIRED`.

## Official block existence evidence

The read-only auditor may query only the frozen four heights
`676713998..676714001` from Hyperliquid's official explorer endpoint and may
retain only:

```text
requested_height, returned_height, block_time_ms, block_hash, num_txs
```

The response must have matching requested/returned height, a non-empty hash,
positive timestamp and non-negative integer transaction count. Raw transaction
bodies are not persisted. HTTP errors, rate limits, malformed responses or
height mismatches fail closed as `OFFICIAL_EVIDENCE_UNAVAILABLE`.

## Decision rules

The gate can become `BOUNDARY_COMPLETENESS_PASS` only when:

1. both disputed heights exist in at least one approved supplement candidate;
2. all mirror copies of each disputed height have one exact identity hash;
3. primary/supplement neighbor heights have no conflicting duplicate; and
4. official explorer evidence does not contradict mirror coverage.

The gate is `BLOCKED_SOURCE_INCOMPLETE` when an official block with
`num_txs > 0` is absent from every metadata-covering local file. A block
present in the official explorer but absent locally is never synthesized as
an empty fill envelope. The structural observation is named
`MISSING_IN_ALL_METADATA_COVERING_FILES`, not a broader claim about any source
outside the imported mirror.

Passing this boundary gate would authorize only the subsequent corpus-wide
overlap proof. It would not itself make the mirror canonical. Failing it keeps:

```text
canonical = false
strategy_authority = NONE
future_outcomes_read = false
collector_changed = false
v4_changed = false
```

## Resource and rollback boundary

- At most seven explicit Parquet files and nine block heights may be read.
- Total selected compressed size must remain below 3 GiB.
- PyArrow `block_number` predicate filtering is required; the result set is
  rejected if it contains a height outside the nine-height window.
- Raw data, Collector, V4, exchange state and capital are immutable.
- The implementation, tests and report can be removed without runtime
  rollback because they have no service or trading authority.

Signature: HYPERLIQUID_CANONICAL_PARTITION_GATE_PLAN_V1_FROZEN

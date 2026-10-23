# Hyperliquid Known-Gap Quarantine Result V1

Date: 2026-08-29  
Status: `PASS_WITH_EXPLICIT_QUARANTINE`  
Authority: `RESEARCH_ONLY_SOURCE_ELIGIBILITY`  
Runtime authority: `NONE`

## Outcome

The 106 GiB imported mirror remains globally non-canonical, but the preferred
hourly family no longer needs to be discarded as one indivisible source. The
frozen known-gap contract was executed against every hourly partition and
produced:

| Evidence | Result |
|---|---:|
| Selected family | `hourly` only |
| Files scanned | 256 |
| Rows scanned | 11,617,639 |
| Compressed bytes scanned | 9,289,843,631 |
| Eligible partitions | 255 |
| Quarantined partitions | 1 |
| Contiguous adjacent boundaries | 254 |
| Exact known quarantined gaps | 1 |
| Unexpected gaps/overlaps | 0 |
| Content-contract failures | 0 |

Decision:
`ELIGIBLE_PARTITIONS_AVAILABLE_WITH_KNOWN_GAP_QUARANTINED`.

## What was quarantined

`node_fills_by_block_hourly_20250727_11.parquet` is excluded as a whole. Its
raw interval is `[2025-07-27T11:00:00Z, 2025-07-27T12:00:00Z)` and it contains
the known absence of blocks `676713999` and `676714000`. No empty or synthetic
fill was inserted.

The zero-window manifest records only source eligibility. Before any causal
event/outcome experiment, its frozen lookback and outcome horizon must expand
the candidate-time exclusion using:

```text
[raw_start - outcome_horizon, raw_end + lookback]
```

## What was proved

All 256 files were streamed from the USB volume. For each file, the exact
schema, metadata row count and extrema, strict block ordering, non-decreasing
block time and `_src` ownership were checked. The 255 cross-file boundaries
were then classified. There was no unexpected structural fault.

This proof applies only to the selected hourly source family and the explicit
contract. The overlapping `batch_upto`, `fills_batch` and `universal` families
were not unioned. `global_canonical=false` remains true.

## Evidence

- Manifest:
  `research_lab/reports/hyperliquid_partition_eligibility_manifest_v1_20260829.json`
- Manifest payload SHA-256:
  `c83e331a69f4e70167702b88094ecc69da9df60325c5af5192681e3304c0979a`
- Manifest file SHA-256:
  `2f0dc366c5e579cf104b4f3bba976dac36ac61b9cecc4b61ef1a4ae03f9df7b8`
- Server test result: 15/15 relevant tests passed with PyArrow; the focused
  quarantine suite passed 6/6.
- Full scan completed successfully with no content-contract failure.
- USB source was mounted read-only at `/mnt/hyperliquid_import_probe`; raw files
  were not rewritten.

## Authorization boundary and next gate

This result authorizes only the next research design step: freeze the actual
forced-deleveraging event construction, causal lookback and outcome horizon,
then generate an experiment-specific expanded exclusion manifest before
reading any future outcome.

It does not authorize a strategy result, promotion, signal generation, demo or
live execution. Collector and V4 were not changed. Rollback is removal of the
new plan, auditor, tests, manifest and result document.

Signature: HYPERLIQUID_KNOWN_GAP_QUARANTINE_PASS_255_OF_256

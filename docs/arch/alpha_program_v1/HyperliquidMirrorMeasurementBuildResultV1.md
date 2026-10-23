# Hyperliquid Mirror Measurement Build Result V1

Date: 2026-08-26  
Status: `MEASUREMENT_BUILD_COMPLETE_CANONICAL_SELECTION_BLOCKED`  
Authority: `RESEARCH_ONLY_MEASUREMENT_BUILD`  
Runtime authority: `NONE`

## Decision

The imported Hyperliquid mirror is usable as a read-only, third-party schema
measurement source. It is not yet a canonical liquidation-event dataset and
does not authorize strategy or future-outcome work.

The measurement build passed its bounded implementation contract:

- the raw mirror was not rewritten;
- Collector and V4 were not imported or changed;
- future price and open-interest outcomes were not read;
- the adapter emits only the liquidated-user leg when both trade legs carry
  the same nested liquidation tag;
- 13/13 unit tests pass in the server PyArrow environment.

## Frozen source evidence

- Repository: `gionuibk/hyperliquid-node-fills-by-block`
- Commit: `754fe22c46b1e061d3594c75815c9e672001964a`
- Authority: `THIRD_PARTY_SCHEMA_MIRROR_ONLY`
- Canonical: `false`
- Parquet files: `1,076`
- Parquet bytes: `113,800,584,822`
- Non-data artifacts: `.gitattributes` and `state/checkpoint_0.json`
- Metadata report:
  `research_lab/reports/hyperliquid_mirror_metadata_profile_v1_20260826.json`
- Metadata report file SHA-256:
  `d8122fed738269586876f408876b3da0e94ebb68b337f4a003977d65d72373e4`

## Family-level result

| Family | Files | Rows including overlaps | Exact coverage result | Decision |
|---|---:|---:|---|---|
| `hourly` | 256 | 11,617,639 | 1 gap, 2 missing blocks, 0 overlapping starts; 256/256 partition checks pass | Preferred evidence family, not complete |
| `batch_upto` | 681 | 80,930,766 | 0 union gaps, 323 overlapping starts | Supplementary only |
| `fills_batch` | 1 | 2,042,594 | Single interval | Supplementary only |
| `universal` | 138 | 46,382,013 | 0 union gaps, 126 overlapping starts | Schema-divergent and excluded |

The published row total is not a unique-event count because the families
overlap. Blind union remains forbidden. Canonical selection is therefore
`NOT_READY_REVIEW_REQUIRED`.

## Bounded liquidation-tag proof

Four explicit early hourly files were scanned:

- compressed bytes read: `83,788,640`;
- block-envelope rows read: `106,998`;
- ordinary fills without sufficient liquidation evidence: `715,178`;
- schema-valid liquidated-user legs emitted: `177`;
- schema-valid counterparty legs counted but not emitted: `177`;
- invalid liquidation candidates: `0`.

Report:
`research_lab/reports/hyperliquid_mirror_liquidation_tag_sample_v2_20260826.json`

Report payload SHA-256:
`907a7576f715915f86d78a505aa5a770530c9316a5e1f0c56e00631e9b6e4718`

Report file SHA-256:
`2d05639a29ebf7cd9e14d4880cca797e95c3dc54d1d0c553c130a66daeb88111`

This proves that the mirror contains structurally usable nested liquidation
tags. It does not prove complete venue coverage, official-source parity,
liquidated position side, causal entry timing or trading edge.

## Next ordered gate

Before any future-outcome or strategy experiment, perform an exact
overlap/deduplication proof and freeze one canonical partition-selection rule.
The gate must resolve the two missing hourly blocks, demonstrate whether
supplementary families can fill them without double counting, and produce a
deterministic event identity/conflict report. Until that review passes, the
hypothesis remains `MEASUREMENT_BUILD_REQUIRED` and
`implementation_authorized: false`.

## 2026-08-27 canonical-partition gate outcome

The ordered boundary gate was executed under
`HyperliquidCanonicalPartitionGatePlanV1.md` and recorded in
`HyperliquidCanonicalPartitionGateResultV1.md`. All seven files whose metadata
can contain the two disputed heights were predicate-read. Neighbor heights
matched exactly across four copies, but heights `676713999` and `676714000`
were absent from every covering file. Hyperliquid's official explorer confirms
the missing blocks exist with 988 and 84 transactions respectively.

Decision: `BLOCKED_SOURCE_INCOMPLETE`. Corpus-wide overlap work, future
outcomes and strategy implementation remain unauthorized until official fill
envelopes for the two blocks, or an independently complete parity-proven
source, repairs the gap.

## Rollback

Restore the pre-hardening module, tests, plan and reports from
`backup/20260826_215129_hyperliquid_mirror_measurement_prechange`, remove this
result document and revert the associated FalsifiabilityCard continuation.
Collector, V4, exchange state and capital require no rollback because they were
not changed.

Signature: HYPERLIQUID_MIRROR_MEASUREMENT_BUILD_RESULT_V1

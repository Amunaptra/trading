# Hyperliquid Batch Source-Partition Audit Result V1

Date: 2026-08-30  
Status: `SOURCE_PARTITION_MANIFEST_READY_31D_RUN_AVAILABLE`  
Authority: `RESEARCH_ONLY_SOURCE_INTEGRITY`  
Runtime authority: `NONE`

## Outcome

The `batch_upto` family passed the fill-coverage prerequisite through the
frozen row-level `_src` ownership rule. The audit read all 681 physical files
and 1,784 physical source-hour occurrences. These map to 1,784 logical source
hours; 1,783 are eligible and one is quarantined.

The longest verified run is:

```text
2025-08-23T09:00:00Z inclusive
2025-10-10T03:00:00Z exclusive
1,146 hours / 47.75 days
```

It exceeds the frozen 744-hour requirement. After reserving the 30-day
prior-only lookback and 24-hour outcome horizon, the structurally usable event
candidate interval is:

```text
2025-09-22T09:00:00Z inclusive
2025-10-09T03:00:00Z exclusive
```

This is fill readiness only. Global canonical remains false and the event study
is still blocked by missing point-in-time Hyperliquid OI.

## Quarantine evidence

`node_fills_by_block/hourly/20250823/8.lz4` is ineligible. Its physical copy in
`batch_upto_20250824_12.lz4_1765110503.parquet` contains block `706113001`
twice with two different raw identities. It was not deduplicated or repaired;
the entire source hour is quarantined and splits the verified timeline.

## Corrected selection model

The rejected footer/min-max greedy chain falsely bridged non-adjacent hours.
For example, the first inspected batch file contains source hours 02 and
18-20 but not 03-17. The successful manifest therefore uses row-level `_src`
hour ownership, not Parquet file intervals. This correction is now enforced by
code and tests.

## Evidence

- Plan: `docs/arch/alpha_program_v1/HyperliquidBatchSourcePartitionAuditPlanV1.md`
- Machine manifest:
  `research_lab/reports/hyperliquid_batch_source_partition_manifest_v1_20260830.json`
- Manifest payload SHA-256:
  `5db3b1a36ddb3c40a1b7ad05f8fa2de1f81d8fc73def3d7f4796234287901835`
- Manifest file SHA-256:
  `01d428b57cafd1b1b76825349774c618dd8ef65f0e4337bab4e978c92ece5c1a`
- Server tests: 13/13 passed with PyArrow.

Collector, V4, exchange state, capital and the read-only USB corpus were not
changed.

Signature: HYPERLIQUID_BATCH_SOURCE_PARTITION_AUDIT_PASS_1146H

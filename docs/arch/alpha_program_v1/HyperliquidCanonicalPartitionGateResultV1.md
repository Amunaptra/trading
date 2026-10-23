# Hyperliquid Canonical Partition Gate Result V1

Date: 2026-08-27  
Status: `BLOCKED_SOURCE_INCOMPLETE`  
Authority: `RESEARCH_ONLY_SOURCE_INTEGRITY`  
Runtime authority: `NONE`

## Decision

The imported third-party Hyperliquid mirror cannot be promoted to a canonical
liquidation-event source. Two real, non-empty official blocks are absent from
every imported file whose Parquet footer interval can contain them.

The fail-fast boundary gate therefore stops before a corpus-wide overlap scan.
No deduplication rule can restore events that are absent from every local copy.

## Reproducible evidence

Report:
`research_lab/reports/hyperliquid_canonical_partition_gate_v1_20260827.json`

Report payload SHA-256:
`2ef0fe64c419f866cbe0f240cfa83c40fd3efad85069ea7103d25c04d0396961`

Report file SHA-256:
`62df34134571066d663559d892ed284aabfbe34787805fecb6dffab6bbd8bb8e`

The metadata-driven audit selected all seven relevant files:

- two hourly boundary files;
- one `fills_batch` file;
- all four universal files whose footer intervals can contain either disputed
  height;
- total selected compressed size: `3,175,691,214` bytes.

The nine-height window was read with a `block_number` predicate. Results:

| Heights | Local result | Copies | Raw identity result |
|---|---|---:|---|
| `676713995..676713998` | Present | 4 each | One exact hash per height |
| `676713999` | Absent | 0 | `MISSING_IN_ALL_METADATA_COVERING_FILES` |
| `676714000` | Absent | 0 | `MISSING_IN_ALL_METADATA_COVERING_FILES` |
| `676714001..676714003` | Present | 4 each | One exact hash per height |

There were no raw identity mismatches in the seven observed neighbor heights.
This independently proves that the selected hourly, fills-batch and universal
copies agree exactly where they have data; it does not repair the absent
heights.

## Official contradiction proof

The bounded official explorer query retained only block headers:

| Height | Official block time ms | Transactions | Mirror |
|---:|---:|---:|---|
| `676713998` | `1753617189452` | 73 | Present, neighbor parity passes |
| `676713999` | `1753617189506` | 988 | Missing from all covering files |
| `676714000` | `1753617189564` | 84 | Missing from all covering files |
| `676714001` | `1753617710963` | 0 | Present, neighbor parity passes |

The official returned heights matched the requested heights and each carried a
non-empty official block hash. Transaction bodies were not persisted. The two
missing blocks must not be synthesized as empty fill envelopes because they
contain `1,072` official transactions in total and their fill outcomes are
unknown.

## Architectural consequence

- `canonical` remains `false`.
- `corpus_wide_overlap_authorized` is `false`.
- No future price/OI outcome join is authorized.
- No entry, side, stop, target, PnL, expert, signal or V4 binding is authorized.
- The imported mirror remains useful for schema and bounded diagnostic work
  only; it cannot establish complete liquidation-event coverage.

The next recovery gate is source acquisition, not parameter or strategy work.
The bounded explorer and free-public-source recovery probes are now complete;
their result is recorded in `HyperliquidMissingBlockRecoveryProbeResultV1.md`.
Explorer transaction details do not expose fill outcomes, and no free,
independent public dataset covers the target date with the required canonical
fill semantics. The remaining authoritative target is the requester-pays
official object `node_fills_by_block/hourly/20250727/11.lz4`, which requires
separate operator authorization. Only after the gap is repaired and resealed
may the corpus-wide overlap proof run.

## Verification and rollback

- Server tests: `9/9 PASS` in the project PyArrow environment.
- Raw Parquet files were not rewritten.
- Collector and V4 were not changed.
- Restore/remove evidence:
  `/srv/ai-server/trading/backup/20260827_000001_hyperliquid_canonical_partition_gate_prechange`.

The implementation, tests, plan, result and report can be removed without
runtime rollback. Exchange state and capital are outside this change.

Signature: HYPERLIQUID_CANONICAL_PARTITION_GATE_BLOCKED_SOURCE_INCOMPLETE

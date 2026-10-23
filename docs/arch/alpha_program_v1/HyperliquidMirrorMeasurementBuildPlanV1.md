# Hyperliquid Mirror Measurement Build Plan V1

Date: 2026-08-26  
Status: `FROZEN_BEFORE_METADATA_PROFILE`  
Authority: `RESEARCH_ONLY_MEASUREMENT_BUILD`  
Runtime authority: `NONE`

## Operator authorization

The operator authorized continuing with the ordered next step after the
physical USB import. This plan permits schema, provenance, coverage and bounded
liquidation-tag measurement only. It does not authorize a strategy, signal,
TradeIntent, Collector, V4 or exchange integration.

## Immutable source boundary

- Local mirror:
  `/srv/ai-server/trading/data_lake/external/hyperliquid-node-fills-by-block`
- Hugging Face repository: `gionuibk/hyperliquid-node-fills-by-block`
- Frozen commit: `754fe22c46b1e061d3594c75815c9e672001964a`
- Authority: `THIRD_PARTY_SCHEMA_MIRROR_ONLY`
- Canonical official-source status: `false`
- Imported Parquet: `1,076` files and `113,800,584,822` bytes.
- Non-Parquet dataset artifacts: `.gitattributes` (`2,461` bytes) and
  `state/checkpoint_0.json` (`40,392` bytes).
- Physical-import evidence:
  `/srv/ai-server/trading/backup/liquidation_usb_import_20260826_010532`.

Raw files are immutable inputs. No normalization or compaction may rewrite
them. Timestamp normalization occurs only in memory at the read boundary.

## Frozen file-family rules

Four Parquet families are recognized:

1. `node_fills_by_block_hourly_YYYYMMDD_H.parquet`
2. `batch_upto_*.parquet`
3. `fills_batch_1_*.parquet`
4. `universal_data_*.parquet`

All non-Parquet files are inventory evidence, not fill data. A future `.cache`
tree is reported explicitly as `DOWNLOAD_CACHE_EXCLUDED`; it is never treated
as fill data. The first profile must report every family separately. Blind
union is forbidden.

- Hourly files are the preferred partition evidence, but a file passes its
  filename partition check only when metadata proves `local_time` is inside
  the named UTC hour. `block_time` may precede the hour by at most two seconds
  because the observed envelope is written just after the underlying block.
- `batch_upto` and `fills_batch_1` are supplementary candidates only. They are
  not automatically merged with hourly files.
- `universal_data` remains
  `SCHEMA_DIVERGENT_FAMILY_UNCLASSIFIED` in V1 and is excluded from a canonical
  union.
- Any gap, overlap, missing statistics, schema drift or partition violation
  leaves canonical selection in `NOT_READY_REVIEW_REQUIRED`.

No percentage overlap threshold exists. Block ranges are compared exactly.
Nested fill deduplication, when explicitly measured, uses the complete
canonical JSON tuple inside one `block_number`; partial identity-field matches
are conflicts, not automatic duplicates.

## LiquidationTagSchemaV1

A fill is `SCHEMA_VALID_LIQUIDATION` only when:

- `liquidation` exists and is a non-null object;
- `liquidatedUser` is a non-empty string;
- `method` is exactly `market` or `backstop`;
- `markPx` is numeric and positive;
- parent `coin` is non-empty;
- parent `side` is `A` or `B`;
- parent `px` and `sz` are numeric and positive;
- parent `time` is a positive integer millisecond timestamp;
- `block_number` is a non-negative integer;
- at least one of `hash`, `oid` or `tid` is present.

`dir=Close Long` or `dir=Close Short` without the nested object is explicitly
`NOT_LIQUIDATION_INSUFFICIENT_EVIDENCE`. Liquidated position side is not
inferred from fill side in this step.

The archive can attach the same liquidation object to both trade legs. A
measurement event is emitted only for the leg whose outer account `address`
equals `liquidatedUser` case-insensitively. The other tagged leg is counted as
`SCHEMA_VALID_LIQUIDATION_COUNTERPARTY_LEG` but is not emitted as a second
liquidation event. Position side still remains unresolved in V1.

## Resource and dependency boundary

- Metadata profiling may open at most 2,000 Parquet footers and 200 GiB of
  referenced files.
- Event reading requires an explicit file list and defaults to at most four
  files, 2 GiB compressed bytes, 250,000 block-envelope rows and 10,000 valid
  output liquidation events.
- Reads use bounded PyArrow batches. Full-table materialization is forbidden.
- The module imports no kline, OI, funding, feature, strategy or execution
  component.

## Mandatory output fields

Every report must structurally carry:

```text
authority = THIRD_PARTY_SCHEMA_MIRROR_ONLY
canonical = false
runtime_authority = NONE
strategy_authority = NONE
future_outcomes_read = false
collector_changed = false
v4_changed = false
```

## What remains blocked

- Official canonical-source promotion and 12/12 completeness PASS.
- Future-price or OI outcome joins.
- Entry, exit, side, stop, target, horizon, cost or PnL inference.
- Strategy expert, signal, TradeIntent, service, timer, Collector or V4 wiring.
- Any claim that mirror coverage proves liquidation-feed completeness.

Signature: HYPERLIQUID_MIRROR_MEASUREMENT_BUILD_V1_FROZEN

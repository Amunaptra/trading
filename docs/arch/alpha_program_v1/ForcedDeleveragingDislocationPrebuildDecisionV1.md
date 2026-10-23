# Forced-Deleveraging Dislocation Prebuild Decision V1

Date: 2026-08-23  
Status: `MEASUREMENT_BUILD_REQUIRED_CANONICAL_LIQUIDATION_FEED_MISSING`  
Scope: read-only source, observability and capacity pre-check  
Runtime authority: `NONE`

## Decision

Do not build a strategy expert, signal, TradeIntent adapter, service, timer,
V4 integration or exchange path from the current evidence.

The economic mechanism is real enough to remain research-eligible: forced,
price-insensitive liquidation flow can deepen a dislocation. It is not yet an
executable trading rule in this project. The source's strongest result occurs
inside the liquidation event window, while its deleverage classification uses
the open-interest trough over `[t, t+2h]`. Entering before that window closes
would use information not yet known; entering afterwards has no source-backed
post-event expectancy claim.

This is the `MEASUREMENT_BUILD_REQUIRED` state already defined by ADR-001, not
a negative PnL verdict and not project shutdown.

## Primary-source boundary

Source repository commit:
`fe8e96ac2d22bc0fd40fd032f3075f2d47ec4f04`.

- Study universe: BTC and ETH perpetuals on Hyperliquid, August-December 2025.
- Sample: 162 liquidation-triggered events; 38 deleverage and 28 churn events
  in the headline contrast.
- Strongest result: roughly 0.55 percentage points of additional peak
  dislocation at equal liquidation size in the powered 95th-percentile
  specification.
- Bounded result: raw persistence is largely mediated by move magnitude and
  size-independent recovery remains unresolved.
- Explicit exclusion: the source makes no trading-strategy, PnL, entry or exit
  claim.
- Free prototype: a joint extreme in one-hour OI change and one-hour downside
  return is defined, but no prototype PnL/result table is published.

Primary records:

- https://github.com/edwinyeeshunwan/forced-or-frantic
- https://github.com/edwinyeeshunwan/forced-or-frantic/blob/main/00_Design_Spec.md
- https://github.com/edwinyeeshunwan/forced-or-frantic/blob/main/robustness_results.md
- https://github.com/edwinyeeshunwan/forced-or-frantic/blob/main/Forced_or_Frantic_Working_Paper.pdf

## Architecture conformance

ADR-001 K2 is binding: a liquidation-cascade hypothesis cannot start without a
canonical liquidation-event feed and proven event-time coverage. Price and OI
alone may be called a joint-extreme proxy; they must not be relabelled as an
observed liquidation cascade.

The novelty checker initially returned `OPERATOR_REVIEW_REQUIRED` because this
mechanism was absent from the machine registry. That was a registry coverage
gap, not build authorization. The registry now records the prior ADR boundary
and this prebuild result.

No component in the live chain is bypassed or changed:

```text
Collector / Historical Store
  -> Shared Causal Feature Engine
  -> Soft Market Context / Regime
  -> Independent Strategy Expert
  -> Cost Gate
  -> Portfolio & Risk Allocator
  -> immutable Alpha TradeIntent
  -> V4 ExecutionPlan / Final Guard
  -> Binance Futures Demo
```

The work in this decision remains before the Strategy Expert node.

## Outcome-free local capacity evidence

Machine report:
`research_lab/reports/forced_deleveraging_prebuild_capacity_v1_20260823.json`.

Operator-readable Turkish evaluation card:
`docs/arch/alpha_program_v1/ForcedDeleveragingEvaluationCardTRV1.md`.

- Outcomes, future paths, fill, PnL, stop and target fields read: `false`.
- Causal proxy: closed 1h return <= its prior-only trailing 720-hour 5th
  percentile and as-of 1h OI change <= its prior-only trailing 720-hour 1st
  percentile; OI age <=30 minutes; triggers merge within 120 minutes; fixed
  per-symbol 24h independence.
- Source-matched BTC/ETH: 7 independent proxy events, 5 UTC days, 2 symbols.
  No candidate-specific numerical minimum was frozen before this audit, so
  this is `OBSERVED_NO_FROZEN_GATE`, not a formal capacity-gate failure.
- Diagnostic core10: 47 events, 23 days, 10 symbols; concentrated at 17.02%
  in one symbol and 14.89% in one day.
- Current `TRADING` broad proxy: 774 events, 93 days, 208 symbols; maximum
  symbol share 1.29%, maximum day share 4.39%.
- The broad result is not source-backed outside BTC/ETH, is not
  survivorship-free, and cannot establish a liquidation mechanism or edge.
- No strategy performance verdict exists: entry, side, stop, target, horizon,
  costs, regime, MFE/MAE, PnL, PF and confidence intervals were not evaluated.

Report payload SHA-256:
`47fbffa7305b5773e8946b1ae18d2370583e2cefcbc7b613e4f7216caef05a2f`.
Report file SHA-256:
`e20c3e1649dc00d9dbd6b24dc036766541a1724e30357beac44cfe52cc26db77`.

## Research-lake evidence

The prior Parquet research lake had stopped near 2026-08-10 because its daily
update scripts had no active scheduler. A bounded 15-day refresh was performed
without changing Collector or V4.

- Static research list: 244 symbols.
- Binance current status: 241 `TRADING`, 3 `SETTLING` (`IPUSDT`, `NFPUSDT`,
  `VANRYUSDT`).
- Fresh active coverage: 241/241 for closed 1h kline, OI and funding.
- Recent 15-day 1h kline internal gaps: 0.
- Recent 15-day OI gaps: 29 slots across 13 symbols; no imputation. Strict
  rolling eligibility excludes affected windows.
- One historical OI duplicate exists for SOLVUSDT at
  `2026-05-13T20:30:00Z`; decision loading deduplicates `keep_last`. The sealed
  historical Parquet was not silently rewritten.

The OI updater's 12-hour request window was replaced with a period-aware
499-interval window, respecting Binance's 500-row limit. A BTC 15-day proof
returned 1,440 unique rows in 3 pages instead of about 30. Full 244-symbol
market-flow refresh completed without warnings. Deployed updater SHA-256:
`7df32ca8995aba1aa231f529b27c4e233ab5a73cc9721617d4603a1a53762613`.

## Reopen conditions

Only one of these paths may reopen the mechanism:

1. A research-only canonical liquidation-event dataset/feed with event-time
   semantics, coverage, venue ownership and integrity evidence is approved and
   built; or
2. the operator explicitly approves a new OI+price proxy hypothesis that does
   not claim to observe liquidation, with a frozen causal entry time, horizon,
   stop/target, CostModelV1 treatment, universe and sealed split before any
   outcome is read.

Either path requires a new operator ADR/countersign. The broad 774-event proxy
count is not that approval.

## 2026-08-23 source-feasibility continuation

The operator authorized the next ordered research-only step. Its pre-outcome
identity card and result are:

- `LiquidationSourceFeasibilityAuditPlanV1.md`
- `LiquidationSourceFeasibilityAuditResultV1.md`

Binance's market liquidation WebSocket is a documented latest-only 1000 ms
snapshot and therefore cannot be the canonical complete feed. Binance public
historical data has no liquidation class, and `/fapi/v1/forceOrders` is
user-account-only. Hyperliquid official node fills remain the strongest
canonical candidate, with Hydromancer Reservoir as a practical transformed
candidate requiring independent parity proof. Both raw probes are currently
blocked because the live research host has no AWS credentials and the buckets
are requester-pays. No ingestion, outcome run or runtime change is authorized.

A fail-closed inventory-only auditor is now deployed at
`research_lab/alpha_program_v1/liquidation_source_access_audit.py`. Its bounded
2025-10-10 run returned `ProfileNotFound` for both prefixes, downloaded zero
objects, read no outcomes and produced
`research_lab/reports/liquidation_source_access_audit_v1_20260823.json`.
Seven unit tests pass. A public Hugging Face mirror independently confirms the
hourly block-envelope/raw fill shape, but remains
`THIRD_PARTY_SCHEMA_MIRROR_ONLY` and cannot satisfy completeness or parity.

## 2026-08-26 mirror-measurement continuation

The operator authorized importing and measuring the pinned public mirror. The
read-only build and result are recorded in:

- `HyperliquidMirrorMeasurementBuildPlanV1.md`
- `HyperliquidMirrorMeasurementBuildResultV1.md`
- `research_lab/reports/hyperliquid_mirror_metadata_profile_v1_20260826.json`
- `research_lab/reports/hyperliquid_mirror_liquidation_tag_sample_v2_20260826.json`

The 1,076-file, 113,800,584,822-byte Parquet mirror contains structurally valid
nested liquidation tags. A bounded four-file scan emitted 177 liquidated-user
legs and suppressed the corresponding 177 counterparty legs. However, the four
file families overlap and the preferred hourly family has an exact two-block
gap. Canonical selection remains `NOT_READY_REVIEW_REQUIRED`; no future
outcomes, strategy implementation, signal or V4 binding is authorized. The
next gate is exact family overlap/deduplication and canonical partition proof.

## 2026-08-27 canonical-partition gate result

The fail-fast boundary gate selected all seven files whose metadata intervals
could contain heights `676713999` or `676714000`. Seven neighboring heights
matched exactly across four local copies, while both disputed heights were
absent from every covering file. The bounded official Hyperliquid explorer
check proves those blocks exist and contain 988 and 84 transactions.

The result is `BLOCKED_SOURCE_INCOMPLETE`, recorded in
`HyperliquidCanonicalPartitionGateResultV1.md` and
`research_lab/reports/hyperliquid_canonical_partition_gate_v1_20260827.json`.
Corpus-wide overlap work is not authorized because deduplication cannot restore
missing source events. The mechanism remains research-eligible but cannot move
to outcome testing or strategy implementation until the missing official fill
envelopes, or an independently complete parity-proven source, repairs the gap.

## Rollback

Restore the registry and changelog files from either pre-change backup, remove
this decision, its FalsifiabilityCard and the new capacity report, and reindex
Nomic. Restore the old market-flow updater from the separate script backup if
required. Collector, Feature Engine, MarketContext, V4, exchange and capital
need no rollback because they were not modified.

## 2026-08-28 missing-block recovery result

The bounded recovery work is closed in
`HyperliquidMissingBlockRecoveryProbeResultV1.md`. Hyperliquid explorer
`txDetails` exposed submitted action metadata but no fill-result, partial-fill,
counterparty or liquidation payload for representative successful `Alo` and
`Ioc` orders. A Hub-wide free-source audit found no independent public dataset
that both covers 2025-07-27 and satisfies the canonical
`node_fills_by_block` envelope contract.

The only remaining authoritative target is the single requester-pays official
object `s3://hl-mainnet-node-data/node_fills_by_block/hourly/20250727/11.lz4`.
The live host has no AWS identity, so acquisition now requires explicit
operator authorization for AWS credentials and a potential requester-pays
charge. No fill was synthesized, no outcome was read, and no Collector, V4,
exchange or capital state was changed. The strategy remains `NOT_TESTED` and
the source remains `canonical=false`.

## 2026-08-29 partition-eligibility revision

The global canonical failure above remains true, but its earlier whole-corpus
stop condition is superseded by the narrower contract frozen in
`HyperliquidKnownGapQuarantinePlanV1.md`. The preferred hourly family was
streamed in full: 256 files, 11,617,639 rows and 9,289,843,631 compressed
bytes. All content contracts passed; 254 adjacent boundaries were contiguous,
and the only discontinuity was the exact known two-block gap.

The complete `20250727_11` hourly partition is quarantined. The other 255
partitions are eligible as research inputs under the explicit source contract,
while `global_canonical=false`, `future_outcomes_read=false` and
`strategy_authority=NONE` remain binding. Before outcome testing, the mechanism
card must freeze causal lookback and outcome horizon and expand the excluded
candidate window around the quarantined hour. Evidence is recorded in
`HyperliquidKnownGapQuarantineResultV1.md` and
`research_lab/reports/hyperliquid_partition_eligibility_manifest_v1_20260829.json`.

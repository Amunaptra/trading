# Liquidation-Shock OI-Free Auxiliary Contract V1

Date: 2026-08-31  
Status: `FROZEN_BEFORE_EVENT_OUTCOME_JOIN`  
Authority: `RESEARCH_ONLY_AUXILIARY_EVENT_STUDY`  
Runtime authority: `NONE`

## Purpose and non-substitution boundary

This auxiliary study asks whether an unusually large Hyperliquid long-liquidation
shock has a measurable dislocation and recovery path before open interest is
available. It does not replace or relax
`ForcedDeleveragingEventStudyContractV1`. Without point-in-time Hyperliquid OI,
an event may only be labelled `LIQUIDATION_SHOCK_OI_UNCLASSIFIED`; it may never
be called `DELEVERAGE`, `CHURN` or forced deleveraging.

The study cannot emit a signal, TradeIntent, order, leverage choice, stop,
target or V4 plan. It makes no PnL or executable-edge claim. Official OI may
later enrich the same immutable event identities; it must not change the
trigger, sample membership or split assignment.

Anything learned from this auxiliary study is inadmissible as a parameter or
specification choice for the already frozen OI-conditioned contract. That
contract's headline trial remains independent; auxiliary outcome inspection
cannot be used to revise it indirectly.

## Frozen sources and coverage

- Venue: Hyperliquid only.
- Assets: native `BTC` and `ETH` perpetuals only.
- Fill ownership: only rows whose source hour has `eligible=true` and whose
  physical file equals `logical_owner` in
  `research_lab/reports/hyperliquid_batch_source_partition_manifest_v1_20260830.json`
  (schema `HyperliquidBatchSourcePartitionManifestV1`, payload SHA-256
  `5db3b1a36ddb3c40a1b7ad05f8fa2de1f81d8fc73def3d7f4796234287901835`).
  The same selection owns liquidation and price construction; no other family
  or equivalent physical copy is unioned.
- Frozen verified source run: `2025-08-23T09:00:00Z` inclusive through
  `2025-10-10T03:00:00Z` exclusive, 1,146 consecutive source hours.
- Raw files are immutable and read-only. Collector, V4, exchange and capital
  are outside this contract.
- A fully eligible source hour containing no qualifying liquidation is an
  observed zero. An absent, ineligible or unverified source hour is not a zero;
  it invalidates every dependent rolling or event window.

## Unique trade and liquidation identity

- Price uses BTC/ETH fill trades deduplicated by `tid` across the complete
  selected source run.
- Repeated legs for one `tid` must agree exactly on coin, event time, price and
  size. A conflicting duplicate fails the build closed. Address, side, order
  ID and liquidation annotation are leg attributes and are not part of the
  economic-trade equality check.
- Fill/source ownership reuses the source-manifest boundary tolerance: an event
  may lead or lag its `_src` boundary by at most 2,000 ms and is always binned
  by its actual event time. A larger escape fails closed. A tolerated event
  outside the selected run boundary is counted and excluded, not pulled into
  the run.
- Qualifying long-liquidation flow is only the schema-valid liquidated-user
  leg where event address equals `liquidation.liquidatedUser`, coin is BTC or
  ETH and fill side is `A` (sell/ask).
- Liquidation notional is exact `Decimal(px) * Decimal(sz)`. Counterparty legs
  and short liquidations are excluded.
- The implementation must reuse `classify_liquidation_fill`; it must not create
  a second interpretation of Hyperliquid liquidation legs.

## Frozen trigger construction

All boundaries are UTC and left-closed/right-open.

1. Aggregate qualifying long-liquidation notional into complete 15-minute bins
   per asset. Verified bins without qualifying events retain an observed zero.
2. For each bin, compute the headline threshold from exactly the prior 2,880
   complete bins (30 days), excluding the current bin. The quantile is the
   deterministic nearest-rank value `sorted_values[ceil(p*n)-1]`.
3. A headline raw trigger occurs when positive current-bin notional is greater
   than or equal to prior-only q99. A q95 result is robustness only and cannot
   replace the headline result.
4. Merge raw triggers of the same asset when successive trigger-bin starts are
   no more than 120 minutes apart. Event time `t` is the first trigger-bin
   start. Preserve the complete member-bin list, summed liquidation notional
   and peak-bin intensity.
5. The immutable event ID is a canonical hash of contract version, asset,
   event time, trigger percentile and ordered trigger-bin starts. OI enrichment
   must retain this ID.

The chained merge compares each trigger with the immediately preceding trigger
in the current cluster. It does not compare every trigger only with the first.

The source quarantines imply these candidate-time exclusions:

- raw `[2025-07-27T11:00Z,2025-07-27T12:00Z)` excludes
  `[2025-07-26T11:00Z,2025-08-26T12:00Z)`;
- raw `[2025-08-23T08:00Z,2025-08-23T09:00Z)` excludes
  `[2025-08-22T08:00Z,2025-09-22T09:00Z)`.

The selected verified run and candidate start lie after both exclusions. A
future source extension must recompute them as
`[raw_start - 24h, raw_end + 30d]` rather than silently reuse these dates.

## Frozen price construction

- Produce a compact UTC one-minute path from unique BTC/ETH trades. Minute
  price is exact unique-trade notional divided by unique base volume.
- `P0` remains the unique-trade VWAP over `[t-30m,t-5m)`. Missing or
  non-positive volume invalidates the event.
- Peak adverse price is the minimum completed one-minute VWAP in `[t,t+2h]`.
- Recovery is the first completed one-minute VWAP at or above
  `P0 * (1-10bp)` through `t+24h`, censored at 24 hours.
- The `t+6h` and `t+24h` prices are the last completed one-minute VWAP at or
  before the horizon with maximum as-of age five minutes. Missing coverage
  invalidates that outcome.

These price rules are frozen now, but event-to-future-price joins remain closed
during the pre-outcome build.

Recovery means return to the P0 neighbourhood, not recovery measured from the
adverse trough. Completed-minute peak adverse is a bar-VWAP lower-bound proxy
for excursion magnitude; it is not an intrabar low or a stop-distance claim.

## Split, purge and outcome seal

The structurally usable candidate interval is
`2025-09-22T09:00:00Z` inclusive through `2025-10-09T03:00:00Z` exclusive.
Partial boundary days are discarded. The remaining complete UTC days are split
chronologically and deterministically:

- Development: `[2025-09-23T00:00:00Z, 2025-10-03T00:00:00Z)` (10 days)
- Validation: `[2025-10-03T00:00:00Z, 2025-10-06T00:00:00Z)` (3 days)
- Holdout: `[2025-10-06T00:00:00Z, 2025-10-09T00:00:00Z)` (3 days)

A merged event is eligible for a split only when every trigger member lies in
that split and its full 24-hour outcome horizon ends no later than the split
end. This purges cross-boundary outcome and merge leakage. Historical prior
bins before a split start may be used because they are observable at event
time; no future split outcome may be read.

Stage 1 may build source continuity, unique-trade minute aggregates,
liquidation bins, trigger clusters, immutable event IDs and split assignments.
It must write `event_outcomes_computed=false`. Stage 1 must not join any event
to future prices, calculate recovery/displacement, inspect Validation/Holdout
outcomes or optimize parameters.

The Stage-1 read is bounded to exactly 1,146 selected source hours, at most 515
logical-owner files, 45 GiB physical compressed input, 55,000,000 physical
block rows and streaming batches no larger than 4,096 rows. Exceeding any bound
fails closed. Temporary deduplication artifacts must be written under the
research output namespace, be hash-accounted, and be removable without
touching raw data.

Only after the Stage-1 manifest is written may Development outcomes be opened.
Validation remains sealed until the single frozen Development specification
passes; Holdout remains sealed until Validation passes. At least 30 eligible
Development q99 events are required. Otherwise the terminal result is
`NO_OPPORTUNITY_INSUFFICIENT_SAMPLE`, not a negative-edge verdict and not
permission to tune thresholds.

## Failure, observability and rollback

Any schema error, source-hour escape, conflicting `tid`, missing required
source hour, non-positive price/size, incomplete rolling window or artifact
hash mismatch fails closed. The builder must publish bounded progress,
processed rows/events, duplicate counts, invalid counts, output hashes and all
invariants.

Rollback removes only this auxiliary contract and its research artifacts. It
does not change or roll back the original OI-conditioned contract, raw data,
Collector, V4, exchange state or capital.

Signature: LIQUIDATION_SHOCK_OI_FREE_AUXILIARY_CONTRACT_V1_FROZEN

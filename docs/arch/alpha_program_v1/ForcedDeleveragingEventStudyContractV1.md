# Forced-Deleveraging Event Study Contract V1

Date: 2026-08-30  
Status: `FROZEN_BEFORE_OUTCOME_ACCESS`  
Authority: `RESEARCH_ONLY_EVENT_STUDY`  
Runtime authority: `NONE`

## Purpose and claim boundary

This contract tests a market-structure mechanism, not a trading strategy:
whether unusually large, forced long-liquidation flow followed by open-interest
destruction produces a different dislocation and recovery path from liquidation
flow without comparable open-interest destruction.

It cannot emit a signal, TradeIntent, order, leverage choice or V4 plan. The
event study may describe a post-event path; it may not relabel that path as an
executable entry/exit edge. A strategy contract would require a later operator
ADR after this measurement passes its own evidence gates.

## Frozen scope and source ownership

- Venue: Hyperliquid only.
- Assets: native `BTC` and `ETH` perpetuals only.
- Liquidation source: partition-eligible `node_fills_by_block` hourly/batch
  envelopes under an explicit non-overlapping selection manifest.
- Price source: unique Hyperliquid perp fills, deduplicated by `tid`; Binance
  kline is not substituted for venue price.
- OI source: point-in-time Hyperliquid asset-context history. Binance OI is not
  substituted because venue ownership would be wrong.
- Long-liquidation leg: event address equals `liquidation.liquidatedUser` and
  fill side is `A` (`Ask/Sell`). The counterparty leg is suppressed.
- Unique liquidation identity: canonical block/address/fill identity already
  defined by the mirror measurement contract. No submitted order is inferred
  to be a fill.

## Frozen event construction

All bins and boundaries are UTC and left-closed/right-open.

1. Compute unique liquidated-user long-liquidation notional as
   `Decimal(px) * Decimal(sz)`.
2. Aggregate notional into 15-minute bins per asset.
3. A raw trigger occurs when the bin notional is greater than or equal to the
   prior-only rolling 30-day (2,880 complete 15-minute bins) 99th percentile.
   Current-bin data is excluded from threshold estimation. Missing bins are not
   zero-imputed and invalidate the rolling window.
4. Merge triggers whose trigger-bin starts are no more than 120 minutes apart.
   Event time `t` is the first trigger-bin start. Event liquidation magnitude is
   the sum of unique long-liquidation notional across the merged trigger bins;
   peak intensity is retained separately.
5. Reference price `P0` is unique-trade notional divided by unique base volume
   over `[t-30m, t-5m)`. A missing or non-positive reference invalidates the
   event.

Headline trigger is 99th percentile. A 95th-percentile run is robustness only
and cannot replace a failed headline result.

## Frozen OI conditioning

For every event:

```text
OI_baseline = last point-in-time Hyperliquid OI at or before t-1h
OI_trough   = minimum point-in-time Hyperliquid OI over [t, t+2h]
delta_oi    = OI_trough / OI_baseline - 1
```

OI cadence must be no coarser than 5 minutes; maximum as-of age is 5 minutes.
Missing coverage invalidates classification. The event is:

- `DELEVERAGE` when `delta_oi` is at or below the prior-only trailing 30-day
  10th percentile of eligible event `delta_oi` observations;
- `CHURN` when `delta_oi > -0.5%`;
- `MIDDLE_EXCLUDED` otherwise.

Classification becomes knowable only after `t+2h`. It cannot authorize an
entry before then.

## Frozen outcome horizon

This event study reads price outcomes from `t` through `t+24h`:

- peak adverse log-return in `[t, t+2h]`;
- time to first recovery through `P0 * (1-10bp)`, censored at 24h;
- log price displacement at `t+6h` and `t+24h`;
- transitory share using the frozen source formula, bounded `[0,1]`.

The source makes no PnL claim. Fees, slippage, funding, stops and targets are
therefore not invented in this measurement. They remain mandatory for any
later strategy hypothesis.

## Causal and quarantine windows

The source lookback is 30 days; the outcome horizon is 24 hours. A candidate
time is excluded when its complete dependency interval intersects a raw source
quarantine. For the known raw interval `[2025-07-27T11:00Z,
2025-07-27T12:00Z)`, the frozen candidate-time exclusion is:

```text
[2025-07-26T11:00Z, 2025-08-26T12:00Z)
```

This follows `[raw_start - outcome_horizon, raw_end + lookback]`. No event may
bridge, fill or ignore this exclusion.

## Split and trial policy

After the complete eligible source interval is proven and the 30-day warmup
plus 24-hour terminal trim are applied, remaining UTC time is split
chronologically 60% Development / 20% Validation / 20% Holdout. Boundaries are
rounded outward to full UTC days. Validation remains sealed until a single
Development specification passes its pre-registered measurement and sample
gate; Holdout remains sealed until Validation passes. No parameter search is
authorized: headline trials = 1, declared robustness trigger = 1.

## Pre-outcome readiness gate

Outcome access remains closed unless all are true:

1. selected fill partitions provide at least one uninterrupted 31-day run;
2. exact overlap/dedup/conflict proof passes for every selected non-hourly
   source partition;
3. point-in-time Hyperliquid OI coverage passes cadence, age, completeness and
   venue-ownership checks;
4. unique-trade Hyperliquid price construction passes identity and continuity
   checks;
5. expanded quarantine and split manifests are written before outcomes;
6. Development has at least 30 non-overlapping headline events, otherwise the
   result is `NO_OPPORTUNITY_INSUFFICIENT_SAMPLE`, not a negative edge verdict.

## Failure and rollback

Any missing dependency fails closed without opening outcomes. Raw data is
immutable. Rollback removes this contract and its research-only preflight
artifacts; Collector, V4, exchange and capital require no rollback.

Signature: FORCED_DELEVERAGING_EVENT_STUDY_CONTRACT_V1_FROZEN

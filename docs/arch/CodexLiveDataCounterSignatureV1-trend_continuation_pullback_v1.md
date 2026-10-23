# Codex Live Data Counter-Signature V1

**Hypothesis:** `trend_continuation_pullback_v1`  
**Date:** 2026-07-24  
**Reviewer:** Codex (GPT-5)  
**Scope:** Read-only live universe, data-lake, event-time, auxiliary-data and sample-capacity verification  
**Verdict:** `MEASUREMENT_BUILD_REQUIRED`

## Executive Finding

The hypothesis is structurally more observable than maker/carry/liquidation-cascade strategies: its core trigger can be built from closed 1h/4h OHLCV without queue, partial-fill, cross-venue or borrow assumptions.

It cannot yet receive `PASS_OBSERVABLE` or `PASS_CONSERVATIVE_BOUND`, because the current draft does not define the numeric setup, regime or sealed split required to count qualifying events. In addition, the current data estate lacks an append-only point-in-time universe history and historical quote/spread observations. The correct decision is therefore:

> `MEASUREMENT_BUILD_REQUIRED` — not `INSUFFICIENT_CAPACITY`, because qualifying capacity is not computable until the frozen setup and split contracts exist.

This is not harness implementation authorization.

## Live Evidence

### Universe

Source: `ws_collector/runtime/last_good_universe.json`

- Observed update: `2026-07-24T09:36:27.685410+00:00`
- Mode: `opportunity_mix_plus_dynamic`
- Selected symbols: `77`
- Engine symbols: `74`
- Dynamic extras: `3`
- Effective allowed count in the live universe report: `467`

Only the mutable `last_good_universe.json` snapshot was found as runtime universe state. No append-only historical sequence of universe versions was found. Replaying the current 77-symbol list backward would introduce present-selection/survivorship leakage.

The kline lake itself contains `509` symbols for each of `15m`, `1h` and `4h`. A point-in-time historical universe can therefore be derived from historical bars and a pre-registered liquidity/listing rule, but that contract does not exist yet.

### Kline coverage for the current 77-symbol snapshot

| Timeframe | Symbols with data | Rows | Union calendar days | Earliest | Latest observed open |
|---|---:|---:|---:|---|---|
| 15m | 76/77 | 1,092,484 | 164 | 2026-02-11 | 2026-07-24 08:45Z |
| 1h | 76/77 | 271,476 | 164 | 2026-02-11 | 2026-07-24 08:00Z |
| 4h | 76/77 | 68,332 | 164 | 2026-02-11 | 2026-07-24 08:00Z |

- Missing current symbol: `QTUMUSDT`
- Every available symbol has at least 90 calendar days of kline coverage.
- Internal gap events across the current snapshot: `15m=63`, `1h=77`, `4h=63`.
- Missing interval slots across those gaps: `15m=8,869`, `1h=3,824`, `4h=562`.

These gap counts include symbol-specific listing/trading interruptions and data outages; they are not automatically equivalent to corrupt rows. A sealed dataset must classify and report them before evaluation.

### Event-time semantics

Parquet kline columns:

`open_time, open, high, low, close, volume, close_time, quote_volume, trade_count, taker_buy_base, taker_buy_quote, symbol, timeframe, open_dt`

Positive:

- `open_time` and `close_time` are explicit.
- Historical rows are deduplicated on `symbol + timeframe + open_time`.
- A conservative replay can make a bar available only after `close_time` and enter on the next event.

Limitations:

- Parquet does not retain `observed_at`, `received_at`, `closed`, source endpoint or ingestion revision.
- `update_recent_klines_api.py` requests data through the current time and does not remove the still-open trailing bar before writing. The observed 4h `08:00Z` bar was still open at the `09:36Z` audit.
- The live collector does retain `closed`, `event_time`, `received_at` and latency in its bounded runtime/raw path, but those fields are not preserved in the historical Parquet contract.
- REST polling assigns kline `event_time` differently from the websocket path; the offline contract must use `close_time` as availability truth rather than the current runtime `event_time` field.

Required conservative rule:

> Freeze a dataset at an explicit `as_of`; exclude every row with `close_time >= as_of`; make each accepted row available at `close_time + 1ms`; record dataset/source hash and gap report.

### Quote, spread and execution cost

Current runtime evidence:

- Collector transport: `demo_rest_polling`
- Market environment: `binance_futures_demo`
- Current quote coverage: `77/77`
- Kline and quote connections: healthy
- Observed quote/kline message age: approximately `2.15s`

Historical evidence:

- No historical quote, spread, book-ticker or order-book dataset was found in the data lake.
- `quote_cache_snapshot.json` is a current bounded snapshot, not replay history.

Therefore historical entry spread and effective slippage are not directly observable. The strategy can still be tested only after a pre-registered conservative cost bound is defined. Until then, `cost_completeness` is false.

### Funding and open interest

| Dataset | Current symbols with any data | Total rows | Earliest |
|---|---:|---:|---|
| Funding | 75/77 | 42,624 | 2026-02-13 |
| Open interest | 75/77 | 635,486 | 2026-04-15 |

- Missing both: `QTUMUSDT`, `STXUSDT`
- `SANDUSDT` and `SKYUSDT` histories stop before the audit date.

Funding and OI cannot be mandatory trigger inputs across the current universe without an explicit missingness/restriction policy. For V1 they should be either:

1. optional context/ablation fields with explicit missingness, or
2. a pre-registered universe restriction.

They must not silently change candidate eligibility.

### Demo/live domain boundary

- Historical lake klines come from public Binance USD-M sources (`data.binance.vision` and `https://fapi.binance.com`).
- Current collector runtime is intentionally on `https://demo-fapi.binance.com`.

This source split is an existing operator decision and was not changed. For a closed-bar directional hypothesis it is less severe than a maker/queue strategy, but historical public-market replay and demo forward measurement are not the same domain. Dataset source must be explicit, and replay/forward feature parity must be reported separately.

## Guard 2: Sample Capacity

Raw upper-bound capacity is large:

- `271,476` current-snapshot 1h rows,
- `68,332` current-snapshot 4h rows,
- `164` union calendar days,
- `509` lake symbols with both principal timeframes available at dataset level.

However, the required qualifying counts cannot be computed because these are still `TBD`:

- 4h trend formula and threshold,
- 1h expansion magnitude,
- controlled-pullback depth,
- reclaim condition details,
- invalidation/stop and exit horizon,
- opportunity deduplication/embargo,
- regime definition,
- train/validation/OOS boundaries.

Counting events before these fields are frozen would let the observed count influence the definition and contaminate the hypothesis. Therefore:

- `>=200 sealed-OOS opportunities`: **not yet measurable**
- `>=20 independent days`: **not yet measurable**
- `>=3 regimes`: **not yet measurable**
- `INSUFFICIENT_CAPACITY`: **not established**

## Counter-Signature Decision

`MEASUREMENT_BUILD_REQUIRED`

Reasons:

1. Core closed-kline trigger observability is provisionally supported.
2. Point-in-time universe history is absent; a leakage-safe universe contract is required.
3. Historical quote/spread is absent; a conservative frozen cost model is required.
4. Parquet lacks observed/ingested timestamps and can contain an open trailing bar; a sealed close-time filter and revision contract are required.
5. OI/funding coverage is incomplete and needs an explicit optional/restriction policy.
6. Numeric setup, regime and split definitions are still TBD, so qualifying sample capacity cannot be counted.

## Required Before a New Operator Seal

Claude and Codex must present, without opening OOS:

1. Frozen numeric setup definitions selected only from theory/train data.
2. Point-in-time universe rule, including listing age and historical liquidity eligibility.
3. Sealed dataset contract: `as_of`, source, close-time availability, gaps, dedupe and hash.
4. Conservative cost contract: taker fee, spread/slippage bound and stress multiplier.
5. OI/funding missingness policy.
6. Regime definition and purged split/embargo manifest.
7. Capacity report produced from train/validation only, with sealed-OOS capacity estimated without reading OOS outcomes.

Only after these exist can the card be re-reviewed as `PASS_OBSERVABLE`, `PASS_CONSERVATIVE_BOUND`, `INSUFFICIENT_CAPACITY` or `REJECT_UNIDENTIFIABLE`.

## Signature

**Codex (GPT-5), 2026-07-24**  
Read-only counter-signature. No harness, runtime, config, service or trading behavior was changed.

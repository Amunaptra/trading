# MagnitudeFeasibilityV1 Post-Run Review

Date: 2026-07-27

Authority: offline validation only

Stamp: `NOT_PROMOTION_ELIGIBLE`

## Sealed Result

- Signed report SHA-256:
  `2fa9bfc72d0120307844311365eb3a5eaa1809c82d6c95eef4ab002f41903299`
- Attempt ledger: 727,201 rows.
- Included paired outcomes: 469,460 rows.
- Independent arithmetic reproduced both cohort counts, rates, UTC-day
  bootstrap confidence intervals, side expectancy, profit factor, and all
  artifact hashes exactly.

## Verdict

`INSUFFICIENT_CAPACITY`

This is not a finding that `+1 USDT` movement is absent. The verdict is caused
by outcome-path coverage:

| Cohort | Attempted | Included | Path gap | Total exclusion | Conservative oracle pair rate | Conditional oracle pair rate |
|---|---:|---:|---:|---:|---:|---:|
| 15m to 1h | 581,762 | 385,873 | 191,243 | 33.67% | 23.34% | 35.19% |
| 1h to 4h | 145,439 | 83,587 | 60,801 | 42.53% | 17.99% | 31.31% |

The 15m conservative rate and CI clear the frozen magnitude threshold, but
the exclusion gate correctly prevents a PASS.

## Root Cause

The collector intentionally stores a rotating opportunity universe. It does
not retain a durable point-in-time universe-membership event history.
Therefore a missing future path is ambiguous: the symbol may have rotated out
of collection, or the data may be missing.

The gap is not explained only by delistings. Active symbols including
`IMXUSDT`, `POLUSDT`, `STRKUSDT`, `QNTUSDT`, and `JASMYUSDT` have greater than
99% path-gap rates in the frozen audit window. Binance demo REST returned the
missing historical 1h klines and funding events for sampled symbols, proving
that an isolated research backfill is feasible.

## What Is Proven

- At 200 USDT notional, a cost-bound `+1 USDT` path is not obviously scarce.
- Given a complete path, the hindsight-selected either-side target occurs in
  roughly 31-35% of symbol-anchor pairs.
- A random fixed side is strongly negative. Long/short expectancy ranges from
  approximately `-0.54` to `-0.68 USDT`, with profit factor below 0.27.
- A direction/selection mechanism is still required; oracle availability is
  not executable edge.

## What Is Not Proven

- No strategy has positive expectancy.
- No model can select the winning side before entry.
- No live or demo order should be emitted from this report.
- The present dataset cannot decide the final magnitude verdict because path
  missingness is selection-correlated and exceeds the frozen limit.

## Required Next Step

Build a separate, immutable research overlay from the configured Binance demo
REST venue. Fill only missing 15m, 1h, and funding observations; never alter
the collector data lake or its universe logic. Preserve response provenance,
fail on conflicting existing OHLC values, freeze a new manifest, then run a
new sealed `MagnitudeFeasibilityV1` measurement without changing thresholds.


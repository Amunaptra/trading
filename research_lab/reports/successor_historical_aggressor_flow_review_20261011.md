# Executed flow does not rescue the unchanged native breakout mechanism

## Population and provenance

Read all 120 existing 5m monthly ZIP archives for the ten declared coins,
February 2025–January 2026. Each archive matches the original native run's
SHA before/after reading, month grid, count and OHLC/volume checks. Every native
candidate file matches the published manifest; unchanged 7,884 raw observations
and 6,401 first symbol/side/hour observations are retained. No failed/winning
coin, month or route was removed. Native prices/stops/targets/paths were not
recomputed. Original 1600-hour warm-up is unchanged.

Signal candle and previous 12 closed candles are separate features. Base and
quote measures use direction*(2*taker_buy-total)/total. No future price or
outcome enters measurement. Zero totals remain undefined; no undefined cells
occurred in this cohort. Fixed positive/negative/zero signs describe the physical
balance, not fitted thresholds. Continuous distributions and complete side,
route, coin and month partitions remain in the machine-readable report.

Historical close+1ms visibility is an archive assumption, NOT authenticated
receipt proof. All months were previously inspected and are NOT untouched
validation. This older liquid-coin universe is not the recent microcap cohort.

## Fixed first-observation partitions, combined routes

Table uses signal BASE-volume balance relative to trade direction. Positive
means executed taker buying for a long or selling for a short predominated.
No-touch, censor and same-bar dual-touch observations remain in the JSON.
Columns below show only unambiguous target/stop touches; they are conditional
path diagnostics, not unconditional expectancy, independent trades or net PnL.

| Horizon | Side | Signal flow | Target first | Stop first | Ideal resolved sum (2T-S) |
|---|---|---|---:|---:|---:|
| 120m | Long | Positive | 623 | 1,617 | -371R |
| 120m | Long | Negative | 183 | 390 | -24R |
| 120m | Short | Positive | 598 | 1,515 | -319R |
| 120m | Short | Negative | 143 | 294 | -8R |
| 24h | Long | Positive | 829 | 1,896 | -238R |
| 24h | Long | Negative | 211 | 444 | -22R |
| 24h | Short | Positive | 781 | 1,739 | -177R |
| 24h | Short | Negative | 156 | 306 | +6R |

The short/opposed-flow 24h cell is only +0.013R per resolved observation BEFORE
costs, from 462 resolved paths. It is not a profitable strategy demonstration:
costs, overlap/capacity, actual fills, Demo basis and profit lock are not modeled.
Its 120m counterpart is negative. Quote-unit partitions give the same broad
result (the short/opposed 24h sum is +5R). Previous-12 balances, positive AND
negative, have negative resolved sums at both horizons for both sides.

Thus a straightforward favorable-flow confirmation does not repair this price
mechanism. Do not cherry-pick opposed short flow, a month, or a new cutpoint
from these observed results. This does not prove every flow-based strategy fails
or that an unmeasured persistence/absorption mechanism has been tested.

## Verification and decision

Six new feature/causality tests pass locally and on Linux; combined historical
reader/summary suite has 13 local and same 13 Linux tests. Full saved summary
groups and distributions recompute identically locally; entire report SHA is
3e269fc086d381b531876ec231ad27379630f88dec2110704de112dc8e5c1eba.
Archive and candidate count/hash proofs are retained in that report.

No network requests, downloads, live source/config/service, Collector, V4,
financial rule or order changes. No new retention subscription is justified
as an economic cure by this result. Root economic remedy remains OPEN.

Next research question changes the observable event rather than decorating the
same entry: a confirmed FAILED breakout is a different state from continuation.
Any opposite-direction trade after that event would be a NEW financial model,
not a repair of a missing existing exit, and needs its own evidence. The next
contract must retain all original candidates and their non-failure cases; it
must not enter opposite merely because the original later stopped.

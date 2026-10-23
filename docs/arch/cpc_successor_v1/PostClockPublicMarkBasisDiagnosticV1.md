# Post-clock PUBLIC Mark basis diagnostic V1 — 2026-10-17

Cold, read-only diagnostic; no signal/exit/size/trigger-policy promotion.
Existing single-leg perpetual architecture is unchanged.

## Why this is a different question

The full eight-owner source/Last-price reconstruction is already complete.
Do not repeat its source/body/flow/age or prior same-second trade-price queries.
New question: at the SAME clocks, does PUBLIC Mark reach the original protective
levels, and does PUBLIC Last-vs-Mark explain the observed A counterexample?
Original protective workingType is MARK_PRICE; PUBLIC Last is not that series.
A is exploratory/known, and all eight known outcomes stay in the diagnostic.
This is not an unseen profitability experiment or an alpha-selection test.

## Frozen population, acquisition and no-retry boundary

Use all eight owners in `capture_v1.json`, SHA256
`0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3`.
One unsigned public CLI GET per owner (eight invocations, seven symbols),
endpoint `https://fapi.binance.com/fapi/v1/markPriceKlines`, interval1m.
Window: floor(actual entry minute) through end(actual final exit minute).
The maximum holding time is below72minutes; limit100, maximum100 rows/case.
No selected outlier-only query, expanded clock window, symbol substitution,
secondary venue, account endpoint, signed request or order.
Use the installed Binance CLI via its existing Node entry point. Capture both
stdout/stderr evidence, redact credential-like fields, and retain raw hashes.
Do not modify profiles or expose credentials. One process at a time; at least
1.5seconds between invocations. Stop on failure/rate limit, no outer retry.
CLI internal HTTP retries are not counted: report invocations, not eight HTTP
requests. Resume cannot silently refetch completed observations.

## Measurement contract

Validate finite positive OHLC, unique exact1m open/close clocks, complete fixed
grid and requested bounds. Empty/partial data are UNKNOWN, not neutral/losing.
Compare Mark closes with already captured PUBLIC Last5m closes at exact shared
close timestamps. Use the original source stop-risk denominator, not a newly
fitted cutoff or per-outcome normalization.

Record original SL/TP level contact in fully held1m bars only. Exclude extrema
from entry/exit-straddling minutes. A closed price can be used only when its
close timestamp is strictly after entry and no later than actual exit. If both
levels occur in one complete minute, preserve unordered/ambiguous status.
Actual protective changes, fills, fees and realized cash remain the original
Demo facts; no Public executable fill, net return, portfolio or PL replay is
manufactured from Mark OHLC. Last-to-Mark disagreement is not proof of a broken
Demo protection order. Same basis alone does not eliminate cross-venue basis.

## Decision boundary

This may correct interpretation of earlier Last-only diagnostics, or fail to
explain their differences. Neither result authorizes a new live gate, exit,
workingType change, historical cash rewrite, source policy, or economic success
claim. Preserve every winning/excluded control. Qualification of a profitable
single-leg source remains a separate, unfinished objective.

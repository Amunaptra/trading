# Intraday Timing Prebuild Contract V1

Status: `EXECUTED_ONCE_RESULT_REJECTED`  
Hypothesis: `HYP-INTRADAY-HOUR-PAIR-0003-V0`  
Scope: sealed Development only  
Runtime authority: `NONE`

The contract was frozen and deployed before the first outcome run. Its trial
matrix, data boundary, costs, bootstrap and verdict gates were not changed
after outcomes were observed. Result:
`IntradayTimingPrebuildResultV1.md`.

## Economic thesis

Investor information diffusion and overreaction can make an earlier GMT-hour
BTC return predict the sign of a later GMT-hour BTC return on the same day.
This is a fixed calendar-time propagation thesis, not a free trend/reversion
lookback search.

Primary source: Wen, Bouri, Xu and Zhao, *Intraday return predictability in the
cryptocurrency markets: Momentum, reversal, or both*, DOI
`10.1016/j.najef.2022.101733`, SSRN `4080253`.

## Frozen data boundary

- Instrument: `BTCUSDT` Binance USD-M futures.
- Data: official monthly 1h archives already sealed in Alpha Program V1.
- Readable window: Development `[2025-02-01T00:00:00Z,
  2025-12-26T00:00:00Z)` only.
- Validation and Holdout are forbidden.
- Hour index follows the source's GMT convention: hour 1 is 00:00–01:00 UTC,
  hour 24 is 23:00–24:00 UTC.

## Frozen seven trials

| Predictor hour | Target hour | Published sign |
|---:|---:|---:|
| 3 | 5 | -1 |
| 3 | 15 | -1 |
| 3 | 17 | +1 |
| 8 | 22 | +1 |
| 10 | 11 | -1 |
| 12 | 13 | -1 |
| 22 | 23 | -1 |

No other hour pair, sign, symbol, filter, regime interaction or threshold is
eligible in this prebuild run.

## Causal trade observation

For pair `(i,j)` on UTC day `d`:

1. observe the completed return of hour `i`;
2. at the open of later hour `j`, take side
   `sign(published_sign * predictor_return)`;
3. observe exit at the close of hour `j`;
4. one observation per pair/day; no overlapping position exists inside a pair.

This is research arithmetic, not an Alpha TradeIntent or execution plan.

## Frozen economics

- Base round-trip cost: `26 bps`.
- Stress round-trip cost: `39 bps`.
- Gross, NET_BASE and NET_STRESS use the same target-hour return.
- Confidence: deterministic 10,000-resample whole 7-calendar-day block
  bootstrap; seed `57003`.

## Prebuild verdict

A pair may proceed to a full FalsifiabilityCard/harness only if all hold:

- mean NET_BASE > 0;
- 95% block-bootstrap lower bound of NET_BASE > 0;
- mean NET_STRESS >= 0.

Otherwise the hypothesis is `REJECT_PREBUILD_ECONOMICS`. A pass would still
require point-in-time execution metadata, complete lifecycle simulation and a
separate operator decision before any expert build.

## Rollback

Remove this contract, isolated prebuild analyzer/test and its output. No
Collector, Feature Engine, MarketContext, V4, service, configuration or
exchange rollback is required.

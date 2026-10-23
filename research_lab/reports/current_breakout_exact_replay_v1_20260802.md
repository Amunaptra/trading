# Current Breakout Engines Exact Signal Replay V1

Date: 2026-08-02
Authority: offline evidence only
Stamp: NOT_PROMOTION_ELIGIBLE

## Question

Should the current breakout continuation/failure engines be left running while
we wait for more live outcomes, or is there enough evidence for an immediate
architecture decision?

## Frozen Inputs

- Engine implementation: live `strategy_layer.breakout_price_action_v1`
- Registry SHA256: `45c765166a89a71bacc63b6b2b70de92928538a2a3e5a6d151ca9194b8007b74`
- Settings SHA256: `8eb3e48a7a522db09ddae524c175373fed0b49aa11846622544991dfbd519b9c`
- Universe SHA256: `2648d260d59600ed5148f16532ad0bfc021ecc84642bd4dfd23421d528664bd9`
- Entry window: `[2026-05-04, 2026-07-25)`
- Outcome data through: `2026-08-02T12:00:00Z`
- Symbols loaded: 78
- Event JSONL SHA256: `9ff15f20e71163535d86ce3c56aa6bf33e604670de8cf7640a3f3354167a583e`
- Report payload SHA256: `8feafbd3654d495845de207e2dd2587a36f82f14d0923c0e42022427f6545cc8`

The same frozen inputs were replayed twice. Both runs produced the same event
JSONL SHA256.

## Method

- Imported the live continuation and failure engine classes directly.
- Rebuilt plans point-in-time from closed 5m/15m/1h/4h production-public bars.
- Evaluated both reference fill and 0.15% adverse bounded-IOC fill scenarios.
- Applied current risk-normalized notional and plan cost assumptions.
- Applied the implemented initial stop plus closed-5m ATR/MFE trail.
- Existing stop wins same-bar ambiguity; a trail update starts on the next bar.
- Included point-in-time funding events.
- Did not apply the registry `time_stop`; current V4 code does not consume it.
- Recalculated count, net USDT, expectancy and profit factor independently from
  the event JSONL.

## Results

### Breakout Acceptance Continuation

Reference fill, n=745:

- Net: -377.9700 USDT
- Expectancy: -0.5073 USDT/trade
- Gross before modeled costs: -101.4575 USDT
- Profit factor: 0.4772
- Wins/losses: 284/461
- UTC-day bootstrap expectancy 95% CI: [-0.6822, -0.3155] USDT
- Median MFE/MAE: +0.7745R / -1.0358R
- Median giveback: 1.2325R

0.15% adverse fill, n=745:

- Net: -550.3376 USDT
- Expectancy: -0.7387 USDT/trade
- Gross before modeled costs: -273.2774 USDT
- Profit factor: 0.3341
- UTC-day bootstrap expectancy 95% CI: [-0.8934, -0.5703] USDT

Verdict: **FAIL - statistically and economically negative.** This is not a
fee-only problem: gross PnL is already negative in both fill scenarios.

### Breakout Failure Range Reversal

Reference fill, n=15:

- Net: +5.5495 USDT
- Expectancy: +0.3700 USDT/trade
- Profit factor: 1.4448
- Wins/losses: 8/7
- UTC-day bootstrap expectancy 95% CI: [-0.8673, +1.5894] USDT

0.15% adverse fill, n=15:

- Net: +5.9701 USDT
- Expectancy: +0.3980 USDT/trade
- Profit factor: 1.4785
- UTC-day bootstrap expectancy 95% CI: [-0.8817, +1.7248] USDT

Verdict: **INSUFFICIENT_CAPACITY.** The sign is encouraging, but 15 plans over
10 independent UTC-day clusters cannot establish an edge.

## Capacity And Limits

- 760 unique plans across 82 days: 745 continuation, 15 failure.
- Historical point-in-time Collector universe membership is unavailable; the
  frozen current cohort has survivorship bias.
- Historical spread, depth and Demo/public basis are unavailable. Submit guards
  cannot be replayed, so these are signal-level execution upper bounds.
- Portfolio arbitration was not applied: 9 timestamps had more than 10 plans,
  154 plans belonged to those timestamps, and 61 plans overlapped an earlier
  same-symbol position. Results are not an exact V4 portfolio equity curve.
- Five-minute OHLC cannot reconstruct two-minute mark-path ordering exactly.

These limitations can change portfolio totals, but they do not rescue the
continuation engine: its independent-plan gross PnL is strongly negative and
its clustered confidence interval is fully below zero.

## Decision

Do not passively wait for the current continuation engine to improve by sample
accumulation. It already has adequate negative evidence. Keep the failure
engine as Demo observation only until it has materially more independent
events. The next engineering action should separate continuation from V4
execution while preserving its event stream for diagnosis, then analyze which
entry archetypes cause its negative gross expectancy before proposing a
replacement. This report alone does not authorize that runtime change.


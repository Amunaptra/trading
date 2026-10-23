# Trend-following backtest v1 — design (2026-10-22)

## Context

Second of the three planned candidate engines. Mean-reversion v1
(RSI+Bollinger) was tested in four variants and rejected
(`research_lab/reports/backtest_mean_reversion_v1_rejected_20261022.md`) —
all converged to the same net-negative per-trade result regardless of win
rate, pointing to near-zero raw edge rather than a fixable selection
problem. Trend-following is a different mechanism (ride an established
move rather than catch a reversal) and a different timeframe (1h, lower
frequency, smaller cost drag per unit of time held) — reuses the same
shared backtest harness (`research_lab/backtest_v1/`), same dev/validation
split discipline, same live-cost model.

## Strategy under test: SMA(10/50) crossover

- Timeframe: 1h (confirmed: operator wants "saat başı işlem hesabı").
- Indicators: `fast_sma = SMA(close, 10)`, `slow_sma = SMA(close, 50)`,
  `atr = ATR(high, low, close, 14)` (all already built in
  `indicators.py`/reused as-is, `atr` added in the mean-reversion work).
- Entry: on the bar where `fast_sma` crosses `slow_sma` (not merely
  `fast_sma > slow_sma` continuously — only the crossing bar itself is a
  candidate, matching the existing "signal bar, enter next bar's open"
  no-lookahead convention):
  - `long_cross[i] = fast_sma[i] > slow_sma[i] AND fast_sma[i-1] <= slow_sma[i-1]`
  - `short_cross[i] = fast_sma[i] < slow_sma[i] AND fast_sma[i-1] >= slow_sma[i-1]`
- Entry execution: next bar's (`i+1`) open, as with mean-reversion v1.
- Exit (whichever happens first, scanned bar by bar from entry forward):
  - **Reverse-cross exit**: the opposite crossover occurs (`short_cross`
    while long, `long_cross` while short) — exit at that bar's open (the
    crossover is only confirmed on a closed bar, so exit executes the
    bar after the reverse signal, same as entry).
  - **Initial stop**: `entry_price - atr_stop_multiplier * atr[signal_bar]`
    for long (mirror for short) — a static initial stop set at entry time
    from the signal bar's ATR, not trailing, not recalculated. Default
    `atr_stop_multiplier = 2.0`.
  - No fixed profit target and no bar-count timeout — this is the
    deliberate "let winners run" trend-following philosophy; a position
    can be held for a long time (days/weeks on 1h bars) if the trend
    persists and neither condition fires. (If this produces pathologically
    long holds in practice, that itself is informative and will show up
    in the trade log's `bars_held`.)

## Why a separate engine module, not extending `backtest_engine.py`

Mean-reversion's exit is defined by FIXED levels known entirely at entry
time (target = that cycle's bb_middle, stop = signal bar's extreme ±
buffer). Trend-following's exit depends on a FUTURE EVENT (an opposite
crossover, whenever it happens) in addition to a fixed stop level. Forcing
both into one shared, parameterized exit loop right now would require a
generic "pluggable exit condition" abstraction justified by only two
concrete cases — premature. Two small, independently-readable engine
functions are clearer than one with a callback parameter nobody else uses
yet. If a third strategy later needs the same event-driven-exit shape, the
shared pattern can be extracted then.

## Components (new, alongside the existing mean-reversion ones)

```
research_lab/backtest_v1/
  strategy_trend_following_v1.py   # fast_sma/slow_sma/atr + long_cross/short_cross columns
  backtest_engine_trend_v1.py      # bar-by-bar: reverse-cross-or-stop exit, no target/timeout
```

- `strategy_trend_following_v1.signals(df, *, fast_period=10, slow_period=50, atr_period=14) -> pandas.DataFrame`
  — copy of `df` with `fast_sma, slow_sma, atr, long_cross, short_cross` added.
- `backtest_engine_trend_v1.run(df, *, commission_rate, slippage_bp, atr_stop_multiplier=2.0) -> list[dict]`
  — same trade-dict shape as the mean-reversion engine (`side, entry_index,
  entry_price, exit_index, exit_price, exit_reason` — reason is `'reverse_cross'`
  or `'stop'` here, never `'target'`/`'timeout'` — `gross_pnl_pct, net_pnl_pct, bars_held`).
  Same no-lookahead, same at-most-one-position-open-at-a-time convention,
  same NaN-gap robustness (skip unevaluable bars rather than crash) as the
  mean-reversion engine — these are proven, reusable behaviors, just not
  factored into a shared function yet.

## CLI reuse

`run_backtest_once.py` gets a `--strategy {mean_reversion,trend_following}`
flag (default `mean_reversion`, preserving every existing invocation)
dispatching to the matching `signals`/`run` pair. `aggregate_report`,
`kline_loader.load`, the dev/validation date handling, and the cost
constants are shared unchanged.

## Methodology (same discipline as mean-reversion v1)

- Development period: 2026-02-01 → 2026-08-31, same 244-symbol universe.
- Validation: 2026-09-01 → 2026-10-21 (already backfilled during the
  mean-reversion work), read once, after the rule is frozen — not
  attempted until this family's dev-period tuning is done or rejected.
- No lookahead, same live cost model (0.04% taker ×2 + 6bp slippage).

## Out of scope

- Any live deployment.
- Portfolio-level sizing (same per-trade, one-unit convention as
  mean-reversion v1).
- Extracting a shared exit-strategy abstraction (see above — not yet
  justified).

# Mean-reversion backtest engine v1 — design (2026-10-21)

## Context

`cpc_successor_v1` (and CPC V7 before it) was retired after extensive live/
forward testing found no validated entry edge
(`docs/arch/cpc_successor_v1/ADR-003-successor-v1-retirement-no-validated-edge.md`).
Operator decision: stop building complex, multi-gate live systems and
testing ideas by running them forward in Demo; instead build a **shared,
reusable backtest engine** against the project's own historical kline
archive, and test candidate ideas offline, cheaply, before any ever touches
live execution. First candidate idea: mean-reversion (RSI + Bollinger Bands)
— deliberately a different market mechanism than every continuation/
momentum variant already tried and rejected (CPC V7, successor, EXPLOSION,
funding-carry).

This is the first of three planned candidate engines (mean-reversion,
simplified-momentum, trend-following/1h), explicitly sequenced one at a
time rather than built in parallel, to avoid repeating the "build
everything before validating anything" pattern that produced 148+ untested
research reports with no live payoff.

## Data source

- `data_lake/parquet/binance_um/klines/symbol=<SYM>/timeframe=<5m|15m|1h|4h>/year=<YYYY>/month=<MM>/data.parquet`,
  on the live TrueNAS host (`/mnt/SlotEng/Project/trading/...`). Confirmed
  present for 5m/15m/1h/4h, **Feb 2026 through Aug 2026** (7 months) for the
  244-symbol universe in `data_lake/symbols.txt`.
- Sept 2026 → today backfilled via the existing
  `data_lake/scripts/update_recent_klines_api.py` (public Binance Futures
  REST `GET /fapi/v1/klines`, no auth, read-only) — run from
  `ix-trading-maintenance-1` (has pandas/pyarrow/requests/tqdm), writing
  into the same parquet partitioning so it's indistinguishable from the
  original archive once done.
- **Known quirk**: reading multiple month-files as one `pyarrow.dataset`
  raises `ArrowTypeError: Unable to merge... large_string vs
  dictionary<...>` because files written by different pandas/pyarrow
  versions encode the `symbol` column differently. Fix: read each
  `data.parquet` file individually with `pandas.read_parquet`, cast
  `symbol` to plain `str`, then `pandas.concat`.

## Methodology (pre-registered, per this project's own prior discipline)

- **Development period**: 2026-02-01 → 2026-08-31. The RSI/Bollinger
  parameters and exit rule may be tuned against this period only.
- **Validation period**: 2026-09-01 → 2026-10-21 (today). Read **exactly
  once**, after the rule is frozen. The rule is never adjusted in response
  to a validation-period result — if it fails validation, that is the
  answer, not a cue to retune and re-check (this project's own repeated
  past mistake).
- **Universe**: the existing 244-symbol list (`data_lake/symbols.txt`).
  Not the full ~522-symbol universe, to start — matches what's already
  backfilled and keeps the first run fast.
- **No lookahead**: every entry/exit decision at bar `i` may only use data
  from bars `<= i`. Execution happens at bar `i+1`'s open (one-bar latency,
  matching real order lag), never at bar `i`'s own close.

## Strategy under test: RSI + Bollinger mean-reversion v1

- Timeframe: 15m.
- Indicators: `RSI(close, period=14)`, `Bollinger(close, period=20, std=2)`
  (upper/middle/lower bands from a rolling SMA20 ± 2 rolling-stdev).
- Long candidate: bar's `low <= lower_band` AND `RSI <= 30` (both measured
  on the same closed bar `i`).
- Short candidate: bar's `high >= upper_band` AND `RSI >= 70`.
- Entry: next bar's (`i+1`) open, if still within a short admission window
  (first implementation: immediate next bar only — no multi-bar pending
  queue, keeping v1 simple).
- Exit (whichever hits first, checked bar by bar from entry forward):
  - **Target**: price crosses the middle band (`SMA20`) in the favorable
    direction — long: `high >= middle_band`; short: `low <= middle_band`.
  - **Stop**: long — entry bar's `low * 0.995`; short — entry bar's
    `high * 1.005` (0.5% buffer past the signal bar's extreme, protecting
    against the "catching a falling knife" failure mode mean-reversion is
    known for).
  - **Timeout** (safety net, not in the originally-presented design but
    required to keep the engine finite): close at market after 48 bars
    (~12h on 15m) if neither target nor stop has hit.

## Costs (realism, not optimistic assumptions)

Pulled from the same values the live system used
(`execution_layer_v4/config/settings.json`'s taker rate and the
round-trip slippage allowance already established for `cpc_successor_entry_v2`),
not invented fixture numbers. Applied once per round-trip trade.

## Components

```
research_lab/backtest_v1/
  kline_loader.py          # parquet -> clean pandas DataFrame, handles the dtype quirk
  indicators.py            # rsi(), bollinger_bands() - pure, no lookahead
  strategy_mean_reversion_v1.py   # signal generation given an indicator-attached DataFrame
  backtest_engine.py       # bar-by-bar walk-forward simulator, cost-aware, produces a trade log
  run_backtest_once.py     # CLI: symbol list + date range + strategy -> aggregate report JSON
```

- `kline_loader.load(symbol, timeframe, start, end, parquet_root) -> pd.DataFrame`
  (columns: `open_time, open, high, low, close, volume`, UTC-indexed,
  deduplicated, sorted).
- `indicators.rsi(close: pd.Series, period=14) -> pd.Series`,
  `indicators.bollinger_bands(close: pd.Series, period=20, std=2) -> (upper, middle, lower)`.
- `strategy_mean_reversion_v1.signals(df: pd.DataFrame) -> pd.DataFrame`
  (adds `long_candidate`, `short_candidate` boolean columns to a copy of `df`
  that already has `rsi`, `bb_upper`, `bb_middle`, `bb_lower` attached).
- `backtest_engine.run(df_with_signals, *, commission_rate, slippage_bp, stop_buffer_pct=Decimal('0.005'), timeout_bars=48) -> list[dict]`
  (each dict: `entry_time, exit_time, side, entry_price, exit_price,
  exit_reason, gross_pnl_pct, net_pnl_pct, bars_held`).
- `run_backtest_once.py`: CLI reading `--symbols-file`, `--timeframe`,
  `--start`, `--end`, writes `research_lab/reports/backtest_mean_reversion_v1_<period>.json`
  (per-symbol and aggregate win rate / net R / net % stats, matching the
  style of this project's existing report JSON files).

## Testing

TDD throughout. `indicators.py` tested against hand-computed RSI/Bollinger
values on a short synthetic series (values that can be verified by hand or
against a known reference implementation). `strategy_mean_reversion_v1.py`
tested on a synthetic DataFrame with an obvious engineered touch-and-RSI
event. `backtest_engine.py` tested on a synthetic price path where the
expected entry bar, exit bar, exit reason and P&L can be computed by hand
(e.g., a hand-built 10-bar series that touches the lower band then returns
to the middle band exactly 3 bars later). `kline_loader.py` tested against
a small on-disk fixture parquet file reproducing the known dtype-mismatch
quirk, asserting it loads cleanly regardless.

## Out of scope for v1

- The other two candidate engines (simplified-momentum, trend-following) —
  separate design/plan cycles once this one's validation-period result is
  in.
- Any live/Demo deployment — this is backtest-only; nothing here touches
  `execution_layer_v4`, `cpc_successor_v1`, V4, or Collector.
- Position sizing / portfolio-level simulation (multiple concurrent
  symbols competing for capital) — v1 evaluates each symbol independently,
  one notional unit per trade, consistent with how the rejected hypotheses
  earlier in this project were also evaluated (per-trade R, not portfolio
  equity curve). Can be added later if the per-trade result looks
  promising enough to justify it.

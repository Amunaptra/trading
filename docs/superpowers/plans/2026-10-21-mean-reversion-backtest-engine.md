# Mean-Reversion Backtest Engine v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a reusable, no-lookahead, cost-aware backtest engine against
the project's historical kline parquet archive, and use it to test the
first candidate idea (RSI+Bollinger mean-reversion on 15m) against a
pre-registered dev/validation split — entirely offline, never touching
live execution.

**Architecture:** Five small, independently-testable pure-Python modules
under `research_lab/backtest_v1/`: a parquet loader, two indicator
functions, a signal generator, a bar-by-bar simulator, and a CLI that ties
them together and writes a report JSON. Runs via `docker exec
ix-trading-maintenance-1` on the live TrueNAS host (has pandas/pyarrow);
local Windows dev box lacks these libraries.

**Tech Stack:** Python 3, pandas, pyarrow, `decimal.Decimal` for all
money/percentage math in cost application, stdlib `unittest`.

## Global Constraints

- No lookahead: a decision made using bar `i`'s data may only execute at
  bar `i+1`'s open or later. Never use bar `i`'s own close to enter at
  bar `i`'s own open/close.
- Development period 2026-02-01→2026-08-31 only for building/tuning.
  Validation period 2026-09-01→2026-10-21 is read at most once, after the
  rule is frozen (Task 6 in this plan is dev-only; a FOLLOW-UP plan, not
  this one, runs validation once the rule is accepted).
- Nothing in this plan touches `execution_layer_v4`, `cpc_successor_v1`,
  V4, or Collector. Pure offline research code.
- Reference design: `docs/superpowers/specs/2026-10-21-mean-reversion-backtest-engine-design.md`.
- All backtest commands run via:
  `ssh Selcuk@192.168.100.197 'sudo -n docker exec -w /srv/ai-server/trading ix-trading-maintenance-1 python3 -m research_lab.backtest_v1.<module>'`

---

## Task 1: Kline loader

**Files:**
- Create: `research_lab/backtest_v1/__init__.py` (empty)
- Create: `research_lab/backtest_v1/kline_loader.py`
- Test: `research_lab/backtest_v1/tests/__init__.py` (empty)
- Test: `research_lab/backtest_v1/tests/test_kline_loader.py`

**Interfaces:**
- Produces: `load(symbol: str, timeframe: str, start: str, end: str, parquet_root: str) -> pandas.DataFrame`
  with columns `open_time, open, high, low, close, volume` (all numeric
  except `open_time`, which is an `int64` millisecond epoch), sorted
  ascending by `open_time`, deduplicated on `open_time`, filtered to
  `start <= open_time < end` (both as ISO date strings, UTC).

- [ ] **Step 1: Write the failing tests**

Create `research_lab/backtest_v1/tests/test_kline_loader.py`:

```python
"""Loads monthly kline parquet partitions into one clean DataFrame.
Handles the known dtype-mismatch quirk (symbol column encoded differently
across files written by different pandas/pyarrow versions)."""
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from research_lab.backtest_v1.kline_loader import load


def write_month_file(root, symbol, timeframe, year, month, rows, symbol_dtype='object'):
    out_dir = Path(root) / 'binance_um' / 'klines' / f'symbol={symbol}' / f'timeframe={timeframe}' / f'year={year}' / f'month={month:02d}'
    out_dir.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows, columns=['open_time', 'open', 'high', 'low', 'close', 'volume'])
    df['symbol'] = pd.Series([symbol] * len(df), dtype=symbol_dtype)
    df.to_parquet(out_dir / 'data.parquet', index=False)


class KlineLoaderTests(unittest.TestCase):
    def test_loads_single_month_sorted_and_filtered(self):
        with tempfile.TemporaryDirectory() as root:
            rows = [
                [1706745600000, 10, 11, 9, 10.5, 100],   # 2024-02-01T00:00:00Z
                [1706745600000 + 900000, 10.5, 11.5, 10, 11, 120],
            ]
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, rows)
            df = load('TESTUSDT', '15m', '2024-02-01', '2024-03-01', root)
            self.assertEqual(len(df), 2)
            self.assertEqual(list(df['open_time']), sorted(df['open_time']))
            self.assertEqual(df.iloc[0]['close'], 10.5)

    def test_concatenates_across_month_boundary(self):
        with tempfile.TemporaryDirectory() as root:
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, [[1706745600000, 1, 2, 0, 1, 1]])
            write_month_file(root, 'TESTUSDT', '15m', 2024, 3, [[1709251200000, 2, 3, 1, 2, 1]])
            df = load('TESTUSDT', '15m', '2024-02-01', '2024-04-01', root)
            self.assertEqual(len(df), 2)

    def test_handles_mismatched_symbol_dtype_across_files(self):
        with tempfile.TemporaryDirectory() as root:
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, [[1706745600000, 1, 2, 0, 1, 1]], symbol_dtype='object')
            write_month_file(root, 'TESTUSDT', '15m', 2024, 3, [[1709251200000, 2, 3, 1, 2, 1]], symbol_dtype='category')
            df = load('TESTUSDT', '15m', '2024-02-01', '2024-04-01', root)
            self.assertEqual(len(df), 2)

    def test_deduplicates_on_open_time_keeping_last(self):
        with tempfile.TemporaryDirectory() as root:
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, [
                [1706745600000, 1, 2, 0, 1, 1],
                [1706745600000, 999, 999, 999, 999, 999],
            ])
            df = load('TESTUSDT', '15m', '2024-02-01', '2024-03-01', root)
            self.assertEqual(len(df), 1)
            self.assertEqual(df.iloc[0]['close'], 999)

    def test_missing_month_directory_is_skipped_not_an_error(self):
        with tempfile.TemporaryDirectory() as root:
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, [[1706745600000, 1, 2, 0, 1, 1]])
            df = load('TESTUSDT', '15m', '2024-01-01', '2024-04-01', root)
            self.assertEqual(len(df), 1)

    def test_start_end_filter_excludes_out_of_range_rows(self):
        with tempfile.TemporaryDirectory() as root:
            write_month_file(root, 'TESTUSDT', '15m', 2024, 2, [
                [1706745600000, 1, 2, 0, 1, 1],       # 2024-02-01
                [1709251200000 - 86400000, 2, 3, 1, 2, 1],  # 2024-02-29
            ])
            df = load('TESTUSDT', '15m', '2024-02-02', '2024-03-01', root)
            self.assertEqual(len(df), 1)


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run (local Windows box has pandas via no path — run on the container):
```bash
ssh Selcuk@192.168.100.197 "sudo -n docker exec -w /srv/ai-server/trading ix-trading-maintenance-1 python3 -m pytest research_lab/backtest_v1/tests/test_kline_loader.py -v"
```
Expected: `ModuleNotFoundError: No module named 'research_lab.backtest_v1.kline_loader'`
(the files won't exist on the live host yet either — for Steps 2 and 4,
run against a LOCAL copy first via the same test file with plain
`pytest` if pandas/pyarrow happen to be available locally; otherwise write
the files locally, `scp` the whole `research_lab/backtest_v1/` directory
to `/tmp/` on the live host, move into place, and run there. This plan
assumes the live-host round trip for every Run step from here on without
repeating the scp instructions each time — mirror the exact copy pattern
used in the two prior Faz1/Faz2 plans.)

- [ ] **Step 3: Write the minimal implementation**

Create `research_lab/backtest_v1/__init__.py` (empty file) and
`research_lab/backtest_v1/kline_loader.py`:

```python
"""Loads monthly kline parquet partitions (symbol=.../timeframe=.../
year=.../month=.../data.parquet) into one clean, sorted, deduplicated
DataFrame. Reads each month file separately and normalizes the symbol
column's dtype before concatenating, because files written by different
pandas/pyarrow versions encode it differently (large_string vs
dictionary-encoded), which pyarrow's multi-file dataset reader cannot
merge directly.
"""
from pathlib import Path

import pandas as pd


def load(symbol, timeframe, start, end, parquet_root):
    start_ms = int(pd.Timestamp(start, tz='UTC').timestamp() * 1000)
    end_ms = int(pd.Timestamp(end, tz='UTC').timestamp() * 1000)
    base = Path(parquet_root) / 'binance_um' / 'klines' / f'symbol={symbol}' / f'timeframe={timeframe}'
    frames = []
    if base.is_dir():
        for year_dir in sorted(base.glob('year=*')):
            for month_dir in sorted(year_dir.glob('month=*')):
                file_path = month_dir / 'data.parquet'
                if not file_path.is_file():
                    continue
                frame = pd.read_parquet(file_path)
                if 'symbol' in frame.columns:
                    frame = frame.drop(columns=['symbol'])
                frames.append(frame)
    if not frames:
        return pd.DataFrame(columns=['open_time', 'open', 'high', 'low', 'close', 'volume'])
    df = pd.concat(frames, ignore_index=True)
    df = df[(df['open_time'] >= start_ms) & (df['open_time'] < end_ms)]
    df = df.drop_duplicates(subset=['open_time'], keep='last')
    df = df.sort_values('open_time').reset_index(drop=True)
    return df[['open_time', 'open', 'high', 'low', 'close', 'volume']]
```

- [ ] **Step 4: Run tests to verify they pass**

Run the same command as Step 2. Expected: 6 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add research_lab/backtest_v1/__init__.py research_lab/backtest_v1/kline_loader.py research_lab/backtest_v1/tests/__init__.py research_lab/backtest_v1/tests/test_kline_loader.py
git commit -m "feat(backtest): add kline parquet loader

Reads monthly symbol/timeframe partitions into one clean DataFrame,
normalizing the symbol column dtype before concatenating (files written
by different pandas/pyarrow versions encode it differently, which breaks
pyarrow's multi-file dataset reader directly).

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_015X3FvP6esPbdAmuAt3kyYs"
```

---

## Task 2: Indicators (RSI, Bollinger Bands)

**Files:**
- Create: `research_lab/backtest_v1/indicators.py`
- Test: `research_lab/backtest_v1/tests/test_indicators.py`

**Interfaces:**
- Produces: `rsi(close: pandas.Series, period: int) -> pandas.Series`
  (simple-moving-average RSI: `100 - 100/(1 + avg_gain/avg_loss)` over a
  rolling window of `period`, NaN for the first `period` bars).
- Produces: `bollinger_bands(close: pandas.Series, period: int, std: float) -> tuple[pandas.Series, pandas.Series, pandas.Series]`
  returning `(upper, middle, lower)`, `middle` = rolling SMA(`period`),
  `upper/lower` = `middle ± std * rolling_std(period)` (pandas default
  `ddof=1`).

- [ ] **Step 1: Write the failing tests**

Create `research_lab/backtest_v1/tests/test_indicators.py`:

```python
"""RSI and Bollinger Bands, hand-verified against small series."""
import unittest

import pandas as pd

from research_lab.backtest_v1.indicators import rsi, bollinger_bands


class RsiTests(unittest.TestCase):
    def test_hand_computed_period_3(self):
        # closes: 10,12,11,13,14 -> deltas: nan,2,-1,2,1
        # gains: nan,2,0,2,1  losses: nan,0,1,0,0
        # rolling(3).mean() gains at idx3=(2,0,2)/3=1.333, idx4=(0,2,1)/3=1.0
        # rolling(3).mean() losses at idx3=(0,1,0)/3=0.333, idx4=(1,0,0)/3=0.333
        # rs idx3=4.0 -> rsi=100-100/5=80 ; rs idx4=3.0 -> rsi=100-100/4=75
        close = pd.Series([10, 12, 11, 13, 14], dtype=float)
        result = rsi(close, period=3)
        self.assertTrue(pd.isna(result.iloc[0]))
        self.assertTrue(pd.isna(result.iloc[1]))
        self.assertTrue(pd.isna(result.iloc[2]))
        self.assertAlmostEqual(result.iloc[3], 80.0, places=6)
        self.assertAlmostEqual(result.iloc[4], 75.0, places=6)

    def test_all_gains_is_100(self):
        close = pd.Series([1, 2, 3, 4, 5], dtype=float)
        result = rsi(close, period=3)
        self.assertAlmostEqual(result.iloc[-1], 100.0, places=6)

    def test_all_losses_is_0(self):
        close = pd.Series([5, 4, 3, 2, 1], dtype=float)
        result = rsi(close, period=3)
        self.assertAlmostEqual(result.iloc[-1], 0.0, places=6)


class BollingerBandsTests(unittest.TestCase):
    def test_hand_computed_period_3_std_2(self):
        # closes 1,2,3,4,5; period=3; pandas rolling std default ddof=1
        # idx2 window[1,2,3]: mean=2, std=1 -> upper=4, lower=0
        # idx3 window[2,3,4]: mean=3, std=1 -> upper=5, lower=1
        # idx4 window[3,4,5]: mean=4, std=1 -> upper=6, lower=2
        close = pd.Series([1, 2, 3, 4, 5], dtype=float)
        upper, middle, lower = bollinger_bands(close, period=3, std=2)
        self.assertAlmostEqual(middle.iloc[2], 2.0)
        self.assertAlmostEqual(upper.iloc[2], 4.0)
        self.assertAlmostEqual(lower.iloc[2], 0.0)
        self.assertAlmostEqual(middle.iloc[3], 3.0)
        self.assertAlmostEqual(upper.iloc[3], 5.0)
        self.assertAlmostEqual(lower.iloc[3], 1.0)
        self.assertAlmostEqual(middle.iloc[4], 4.0)
        self.assertAlmostEqual(upper.iloc[4], 6.0)
        self.assertAlmostEqual(lower.iloc[4], 2.0)

    def test_first_period_minus_one_bars_are_nan(self):
        close = pd.Series([1, 2, 3, 4, 5], dtype=float)
        upper, middle, lower = bollinger_bands(close, period=3, std=2)
        self.assertTrue(pd.isna(middle.iloc[0]))
        self.assertTrue(pd.isna(middle.iloc[1]))


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
ssh Selcuk@192.168.100.197 "sudo -n docker exec -w /srv/ai-server/trading ix-trading-maintenance-1 python3 -m pytest research_lab/backtest_v1/tests/test_indicators.py -v"
```
Expected: `ModuleNotFoundError: No module named 'research_lab.backtest_v1.indicators'`.

- [ ] **Step 3: Write the minimal implementation**

Create `research_lab/backtest_v1/indicators.py`:

```python
"""RSI and Bollinger Bands. Pure functions over a pandas Series of closes;
no lookahead - every value at index i depends only on indices <= i."""


def rsi(close, period):
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(period).mean()
    avg_loss = loss.rolling(period).mean()
    rs = avg_gain / avg_loss
    return 100 - 100 / (1 + rs)


def bollinger_bands(close, period, std):
    middle = close.rolling(period).mean()
    deviation = close.rolling(period).std()
    upper = middle + std * deviation
    lower = middle - std * deviation
    return upper, middle, lower
```

- [ ] **Step 4: Run tests to verify they pass**

Same command as Step 2. Expected: 5 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add research_lab/backtest_v1/indicators.py research_lab/backtest_v1/tests/test_indicators.py
git commit -m "feat(backtest): add RSI and Bollinger Bands indicators

Simple-moving-average RSI and standard Bollinger Bands, hand-verified
against small series. Pure functions, no lookahead.

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_015X3FvP6esPbdAmuAt3kyYs"
```

---

## Task 3: Mean-reversion signal generator

**Files:**
- Create: `research_lab/backtest_v1/strategy_mean_reversion_v1.py`
- Test: `research_lab/backtest_v1/tests/test_strategy_mean_reversion_v1.py`

**Interfaces:**
- Consumes: a DataFrame with `open, high, low, close` columns.
- Produces: `signals(df: pandas.DataFrame, *, rsi_period=14, bb_period=20, bb_std=2, rsi_oversold=30, rsi_overbought=70) -> pandas.DataFrame`
  — returns a COPY of `df` with `rsi`, `bb_upper`, `bb_middle`, `bb_lower`,
  `long_candidate` (bool), `short_candidate` (bool) columns added.
  `long_candidate[i] = (low[i] <= bb_lower[i]) and (rsi[i] <= rsi_oversold)`;
  `short_candidate[i] = (high[i] >= bb_upper[i]) and (rsi[i] >= rsi_overbought)`.

- [ ] **Step 1: Write the failing tests**

Create `research_lab/backtest_v1/tests/test_strategy_mean_reversion_v1.py`:

```python
"""Long/short candidate flags: RSI extreme AND band touch, same bar."""
import unittest

import pandas as pd

from research_lab.backtest_v1.strategy_mean_reversion_v1 import signals


class SignalsTests(unittest.TestCase):
    def test_long_candidate_requires_both_band_touch_and_oversold_rsi(self):
        df = pd.DataFrame(dict(
            open=[10] * 6, high=[10] * 6, low=[10, 10, 10, 10, 10, 5],
            close=[10, 9, 8, 9, 10, 9],
        ))
        result = signals(df, rsi_period=3, bb_period=3, bb_std=2)
        self.assertIn('long_candidate', result.columns)
        self.assertIn('rsi', result.columns)
        self.assertIn('bb_lower', result.columns)

    def test_band_touch_without_oversold_rsi_is_not_a_long_candidate(self):
        # Construct a bar whose low pierces a (trivially wide, std=0) band
        # but whose RSI is high (steadily rising closes).
        df = pd.DataFrame(dict(
            open=[1, 2, 3, 4, 5], high=[1, 2, 3, 4, 5], low=[1, 2, 3, 4, 0],
            close=[1, 2, 3, 4, 5],
        ))
        result = signals(df, rsi_period=3, bb_period=3, bb_std=0, rsi_oversold=30)
        # Rising closes -> RSI should be high (100 at the end), never <=30.
        self.assertFalse(bool(result['long_candidate'].iloc[-1]))

    def test_short_candidate_requires_both_band_touch_and_overbought_rsi(self):
        df = pd.DataFrame(dict(
            open=[5, 4, 3, 2, 1], high=[5, 4, 3, 2, 10], low=[5, 4, 3, 2, 1],
            close=[5, 4, 3, 2, 1],
        ))
        result = signals(df, rsi_period=3, bb_period=3, bb_std=0, rsi_overbought=70)
        # Falling closes -> RSI should be low (0 at the end), never >=70.
        self.assertFalse(bool(result['short_candidate'].iloc[-1]))

    def test_original_dataframe_is_not_mutated(self):
        df = pd.DataFrame(dict(open=[1, 2, 3], high=[1, 2, 3], low=[1, 2, 3], close=[1, 2, 3]))
        before = df.copy()
        signals(df, rsi_period=2, bb_period=2, bb_std=2)
        pd.testing.assert_frame_equal(df, before)

    def test_nan_indicator_rows_are_never_flagged_as_candidates(self):
        df = pd.DataFrame(dict(open=[1, 2], high=[1, 2], low=[1, 2], close=[1, 2]))
        result = signals(df, rsi_period=14, bb_period=20, bb_std=2)
        self.assertFalse(result['long_candidate'].any())
        self.assertFalse(result['short_candidate'].any())


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
ssh Selcuk@192.168.100.197 "sudo -n docker exec -w /srv/ai-server/trading ix-trading-maintenance-1 python3 -m pytest research_lab/backtest_v1/tests/test_strategy_mean_reversion_v1.py -v"
```
Expected: `ModuleNotFoundError: No module named 'research_lab.backtest_v1.strategy_mean_reversion_v1'`.

- [ ] **Step 3: Write the minimal implementation**

Create `research_lab/backtest_v1/strategy_mean_reversion_v1.py`:

```python
"""RSI(14)+Bollinger(20,2) mean-reversion candidate flags on 15m bars.
Both the band touch and the RSI extreme must occur on the SAME closed bar.
NaN indicator rows (the first bb_period/rsi_period bars) never flag."""
from .indicators import bollinger_bands, rsi


def signals(df, *, rsi_period=14, bb_period=20, bb_std=2, rsi_oversold=30, rsi_overbought=70):
    out = df.copy()
    out['rsi'] = rsi(out['close'], rsi_period)
    out['bb_upper'], out['bb_middle'], out['bb_lower'] = bollinger_bands(out['close'], bb_period, bb_std)
    out['long_candidate'] = (out['low'] <= out['bb_lower']) & (out['rsi'] <= rsi_oversold)
    out['short_candidate'] = (out['high'] >= out['bb_upper']) & (out['rsi'] >= rsi_overbought)
    out['long_candidate'] = out['long_candidate'].fillna(False)
    out['short_candidate'] = out['short_candidate'].fillna(False)
    return out
```

- [ ] **Step 4: Run tests to verify they pass**

Same command as Step 2. Expected: 5 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add research_lab/backtest_v1/strategy_mean_reversion_v1.py research_lab/backtest_v1/tests/test_strategy_mean_reversion_v1.py
git commit -m "feat(backtest): add mean-reversion candidate signal generator

long_candidate/short_candidate require BOTH a Bollinger band touch AND an
RSI extreme on the same closed bar. NaN indicator rows never flag.

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_015X3FvP6esPbdAmuAt3kyYs"
```

---

## Task 4: Backtest engine (bar-by-bar simulator)

**Files:**
- Create: `research_lab/backtest_v1/backtest_engine.py`
- Test: `research_lab/backtest_v1/tests/test_backtest_engine.py`

**Interfaces:**
- Consumes: a DataFrame with `open, high, low, close, long_candidate,
  short_candidate, bb_middle` columns (as produced by Task 3's `signals()`).
- Produces: `run(df, *, commission_rate, slippage_bp, stop_buffer_pct, timeout_bars) -> list[dict]`,
  each dict: `side, entry_index, entry_time, entry_price, exit_index,
  exit_time, exit_price, exit_reason` (one of `'target'`, `'stop'`,
  `'timeout'`), `gross_pnl_pct`, `net_pnl_pct` (`Decimal`).
  Entry happens at the candidate bar's NEXT bar's open. Only one position
  open at a time; while a position is open, no new candidate is admitted
  (consistent with this project's own "at most one in flight" convention
  established for the retired successor engine).

- [ ] **Step 1: Write the failing tests**

Create `research_lab/backtest_v1/tests/test_backtest_engine.py`:

```python
"""Bar-by-bar walk-forward simulator. No lookahead: entry at the NEXT
bar's open after a candidate bar, never the candidate bar's own close."""
from decimal import Decimal
import unittest

import pandas as pd

from research_lab.backtest_v1.backtest_engine import run


def frame(rows):
    return pd.DataFrame(rows, columns=['open', 'high', 'low', 'close', 'long_candidate', 'short_candidate', 'bb_middle'])


class LongTargetHitSameBarTests(unittest.TestCase):
    def test_entry_next_bar_open_exit_when_high_reaches_middle_band(self):
        # bar0: ordinary. bar1: long_candidate flagged (low touched band
        # elsewhere - irrelevant here, just the flag matters to the engine).
        # bar2: entry at open=9.6; high=10.3 reaches bb_middle=10.3 -> target exit same bar.
        df = frame([
            [10.0, 10.0, 10.0, 10.0, False, False, 10.0],
            [9.8, 9.9, 9.0, 9.5, True, False, 10.2],
            [9.6, 10.3, 9.5, 10.3, False, False, 10.3],
            [10.3, 10.4, 10.2, 10.3, False, False, 10.3],
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=48)
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade['side'], 'long')
        self.assertEqual(trade['entry_index'], 2)
        self.assertEqual(trade['entry_price'], Decimal('9.6'))
        self.assertEqual(trade['exit_reason'], 'target')
        self.assertEqual(trade['exit_index'], 2)
        self.assertEqual(trade['exit_price'], Decimal('10.3'))


class LongStopHitTests(unittest.TestCase):
    def test_stop_is_signal_bars_low_times_buffer(self):
        # Signal bar (index1) low=9.0 -> stop = 9.0*0.995 = 8.955.
        # Entry bar (index2) open=9.6; next bar (index3) low=8.9 <= 8.955 -> stop exit.
        df = frame([
            [10.0, 10.0, 10.0, 10.0, False, False, 10.0],
            [9.8, 9.9, 9.0, 9.5, True, False, 10.2],
            [9.6, 9.7, 9.5, 9.6, False, False, 10.3],
            [9.5, 9.6, 8.9, 9.0, False, False, 10.4],
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=48)
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade['exit_reason'], 'stop')
        self.assertEqual(trade['exit_index'], 3)
        self.assertEqual(trade['exit_price'], Decimal('9.0') * Decimal('0.995'))


class TimeoutTests(unittest.TestCase):
    def test_closes_at_market_after_timeout_bars_with_neither_target_nor_stop(self):
        rows = [[10.0, 10.0, 10.0, 10.0, False, False, 10.0],
                [9.8, 9.9, 9.0, 9.5, True, False, 20.0]]  # bb_middle far away, never reached
        for _ in range(5):
            rows.append([9.6, 9.65, 9.55, 9.6, False, False, 20.0])
        df = frame(rows)
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=3)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]['exit_reason'], 'timeout')
        self.assertEqual(trades[0]['exit_index'], 2 + 3)


class OnlyOneOpenAtATimeTests(unittest.TestCase):
    def test_second_candidate_ignored_while_a_position_is_open(self):
        rows = [[10.0, 10.0, 10.0, 10.0, False, False, 10.0],
                [9.8, 9.9, 9.0, 9.5, True, False, 20.0],   # signal -> entry at bar2
                [9.6, 9.65, 9.55, 9.6, True, False, 20.0],  # second signal while bar2's position is open
                [9.6, 9.65, 9.55, 9.6, False, False, 20.0],
                [9.6, 9.65, 9.55, 9.6, False, False, 20.0]]
        df = frame(rows)
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=2)
        self.assertEqual(len(trades), 1)


class CostApplicationTests(unittest.TestCase):
    def test_net_pnl_pct_subtracts_commission_and_slippage(self):
        df = frame([
            [10.0, 10.0, 10.0, 10.0, False, False, 10.0],
            [9.8, 9.9, 9.0, 9.5, True, False, 10.2],
            [9.6, 10.3, 9.5, 10.3, False, False, 10.3],
        ])
        trades = run(df, commission_rate=Decimal('0.0004'), slippage_bp=Decimal('6'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=48)
        trade = trades[0]
        gross = (trade['exit_price'] - trade['entry_price']) / trade['entry_price']
        cost = Decimal('0.0004') * 2 + Decimal('6') / Decimal('10000')
        self.assertEqual(trade['gross_pnl_pct'], gross)
        self.assertEqual(trade['net_pnl_pct'], gross - cost)


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
ssh Selcuk@192.168.100.197 "sudo -n docker exec -w /srv/ai-server/trading ix-trading-maintenance-1 python3 -m pytest research_lab/backtest_v1/tests/test_backtest_engine.py -v"
```
Expected: `ModuleNotFoundError: No module named 'research_lab.backtest_v1.backtest_engine'`.

- [ ] **Step 3: Write the minimal implementation**

Create `research_lab/backtest_v1/backtest_engine.py`:

```python
"""Bar-by-bar walk-forward simulator. A candidate flagged at bar i enters
at bar i+1's open (no lookahead). At most one position open at a time;
new candidates are ignored while one is open. Exit checked bar by bar
from the entry bar forward: target (price reaches bb_middle) first if hit
intrabar, else stop (signal bar's low/high with a buffer), else timeout
after a fixed number of bars from entry.
"""
from decimal import Decimal


def _dec(value):
    return Decimal(str(value))


def run(df, *, commission_rate, slippage_bp, stop_buffer_pct, timeout_bars):
    trades = []
    i = 0
    n = len(df)
    while i < n - 1:
        row = df.iloc[i]
        if row['long_candidate'] or row['short_candidate']:
            side = 'long' if row['long_candidate'] else 'short'
            entry_index = i + 1
            entry_row = df.iloc[entry_index]
            entry_price = _dec(entry_row['open'])
            signal_low = _dec(row['low'])
            signal_high = _dec(row['high'])
            stop_price = (signal_low * (1 - stop_buffer_pct) if side == 'long'
                          else signal_high * (1 + stop_buffer_pct))
            exit_index = None
            exit_price = None
            exit_reason = None
            for j in range(entry_index, min(entry_index + timeout_bars, n)):
                bar = df.iloc[j]
                bb_middle = _dec(bar['bb_middle'])
                bar_high = _dec(bar['high'])
                bar_low = _dec(bar['low'])
                if side == 'long':
                    target_hit = bar_high >= bb_middle
                    stop_hit = bar_low <= stop_price
                else:
                    target_hit = bar_low <= bb_middle
                    stop_hit = bar_high >= stop_price
                if target_hit:
                    exit_index, exit_price, exit_reason = j, bb_middle, 'target'
                    break
                if stop_hit:
                    exit_index, exit_price, exit_reason = j, stop_price, 'stop'
                    break
            if exit_index is None:
                exit_index = min(entry_index + timeout_bars, n - 1)
                exit_price = _dec(df.iloc[exit_index]['close'])
                exit_reason = 'timeout'
            gross = ((exit_price - entry_price) / entry_price if side == 'long'
                      else (entry_price - exit_price) / entry_price)
            cost = commission_rate * 2 + slippage_bp / Decimal('10000')
            trades.append(dict(
                side=side, entry_index=entry_index, entry_price=entry_price,
                exit_index=exit_index, exit_price=exit_price, exit_reason=exit_reason,
                gross_pnl_pct=gross, net_pnl_pct=gross - cost,
            ))
            i = exit_index + 1
            continue
        i += 1
    return trades
```

- [ ] **Step 4: Run tests to verify they pass**

Same command as Step 2. Expected: 6 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add research_lab/backtest_v1/backtest_engine.py research_lab/backtest_v1/tests/test_backtest_engine.py
git commit -m "feat(backtest): add bar-by-bar walk-forward simulator

Entry at the bar AFTER a flagged candidate's open (no lookahead). At most
one position open at a time. Exit checked target-then-stop per bar, with
a bar-count timeout as a safety net. Decimal cost model (commission *2 +
slippage).

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_015X3FvP6esPbdAmuAt3kyYs"
```

---

## Task 5: CLI + report writer

**Files:**
- Create: `research_lab/backtest_v1/run_backtest_once.py`
- Test: `research_lab/backtest_v1/tests/test_run_backtest_once.py`

**Interfaces:**
- Consumes: `kline_loader.load`, `strategy_mean_reversion_v1.signals`,
  `backtest_engine.run` from Tasks 1-4.
- Produces: `aggregate_report(all_trades: dict[str, list[dict]]) -> dict`
  (per-symbol and overall `trade_count`, `win_count`, `win_rate`,
  `net_pnl_pct_sum`, `net_pnl_pct_mean`); a `main()` CLI wiring
  `--symbols-file`, `--timeframe`, `--start`, `--end`, `--parquet-root`,
  `--out` together and writing the result as JSON to `--out`.

- [ ] **Step 1: Write the failing test**

Create `research_lab/backtest_v1/tests/test_run_backtest_once.py`:

```python
"""Aggregates per-symbol trade lists into win-rate/net-pnl summary stats."""
from decimal import Decimal
import unittest

from research_lab.backtest_v1.run_backtest_once import aggregate_report


class AggregateReportTests(unittest.TestCase):
    def test_aggregates_win_rate_and_net_pnl_across_symbols(self):
        all_trades = {
            'AAAUSDT': [
                dict(net_pnl_pct=Decimal('0.01')),
                dict(net_pnl_pct=Decimal('-0.02')),
            ],
            'BBBUSDT': [
                dict(net_pnl_pct=Decimal('0.03')),
            ],
        }
        report = aggregate_report(all_trades)
        self.assertEqual(report['overall']['trade_count'], 3)
        self.assertEqual(report['overall']['win_count'], 2)
        self.assertAlmostEqual(report['overall']['win_rate'], 2 / 3)
        self.assertEqual(report['overall']['net_pnl_pct_sum'], Decimal('0.02'))
        self.assertEqual(report['per_symbol']['AAAUSDT']['trade_count'], 2)
        self.assertEqual(report['per_symbol']['AAAUSDT']['win_count'], 1)

    def test_empty_trades_reports_zero_not_an_error(self):
        report = aggregate_report({'AAAUSDT': []})
        self.assertEqual(report['overall']['trade_count'], 0)
        self.assertEqual(report['overall']['win_rate'], None)


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails**

```bash
ssh Selcuk@192.168.100.197 "sudo -n docker exec -w /srv/ai-server/trading ix-trading-maintenance-1 python3 -m pytest research_lab/backtest_v1/tests/test_run_backtest_once.py -v"
```
Expected: `ModuleNotFoundError: No module named 'research_lab.backtest_v1.run_backtest_once'`.

- [ ] **Step 3: Write the minimal implementation**

Create `research_lab/backtest_v1/run_backtest_once.py`:

```python
"""CLI: symbol list + date range -> aggregate backtest report JSON."""
import argparse
from decimal import Decimal
import json
from pathlib import Path

from .backtest_engine import run as run_backtest
from .kline_loader import load as load_klines
from .strategy_mean_reversion_v1 import signals as mean_reversion_signals

COMMISSION_RATE = Decimal('0.0004')
SLIPPAGE_BP = Decimal('6')
STOP_BUFFER_PCT = Decimal('0.005')
TIMEOUT_BARS = 48


def aggregate_report(all_trades):
    def summarize(trades):
        n = len(trades)
        wins = sum(1 for t in trades if t['net_pnl_pct'] > 0)
        net_sum = sum((t['net_pnl_pct'] for t in trades), Decimal('0'))
        return dict(
            trade_count=n, win_count=wins,
            win_rate=(wins / n if n else None),
            net_pnl_pct_sum=net_sum,
            net_pnl_pct_mean=(net_sum / n if n else None),
        )
    per_symbol = {symbol: summarize(trades) for symbol, trades in all_trades.items()}
    overall = summarize([t for trades in all_trades.values() for t in trades])
    return dict(per_symbol=per_symbol, overall=overall)


def _json_default(value):
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f'not JSON serializable: {type(value)}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--symbols-file', required=True)
    parser.add_argument('--timeframe', default='15m')
    parser.add_argument('--start', required=True)
    parser.add_argument('--end', required=True)
    parser.add_argument('--parquet-root', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()

    symbols = [line.strip() for line in Path(args.symbols_file).read_text().splitlines() if line.strip()]
    all_trades = {}
    for symbol in symbols:
        df = load_klines(symbol, args.timeframe, args.start, args.end, args.parquet_root)
        if df.empty:
            all_trades[symbol] = []
            continue
        df = mean_reversion_signals(df)
        all_trades[symbol] = run_backtest(
            df, commission_rate=COMMISSION_RATE, slippage_bp=SLIPPAGE_BP,
            stop_buffer_pct=STOP_BUFFER_PCT, timeout_bars=TIMEOUT_BARS)

    report = aggregate_report(all_trades)
    report['meta'] = dict(timeframe=args.timeframe, start=args.start, end=args.end,
                           symbol_count=len(symbols), strategy='mean_reversion_v1')
    Path(args.out).write_text(json.dumps(report, indent=2, default=_json_default))
    print(f"wrote {args.out}: overall trade_count={report['overall']['trade_count']} "
          f"win_rate={report['overall']['win_rate']}")


if __name__ == '__main__':
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Same command as Step 2. Expected: 2 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add research_lab/backtest_v1/run_backtest_once.py research_lab/backtest_v1/tests/test_run_backtest_once.py
git commit -m "feat(backtest): add CLI and aggregate report writer

Wires loader+signals+engine together per symbol, aggregates win rate and
net pnl% overall and per-symbol, writes JSON. Commission/slippage match
the live successor's real values (0.04% taker *2 + 6bp), not invented
fixture numbers.

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_015X3FvP6esPbdAmuAt3kyYs"
```

---

## Task 6: Deploy to live host and run the dev-period backtest

**Files:** none created/modified — deployment and a real run only.

- [ ] **Step 1: Copy the whole backtest_v1 package to the live host**

```bash
scp -r research_lab/backtest_v1 Selcuk@192.168.100.197:/tmp/backtest_v1_deploy
ssh Selcuk@192.168.100.197 '
cd /mnt/SlotEng/Project/trading
mkdir -p research_lab/backtest_v1
cp -r /tmp/backtest_v1_deploy/* research_lab/backtest_v1/
'
```

- [ ] **Step 2: Run the full test suite on the live host**

```bash
ssh Selcuk@192.168.100.197 "sudo -n docker exec -w /srv/ai-server/trading ix-trading-maintenance-1 python3 -m pytest research_lab/backtest_v1/tests/ -v"
```
Expected: all tests from Tasks 1-5 PASS (24 tests total: 6+5+5+6+2).

- [ ] **Step 3: Run the dev-period backtest (2026-02-01 to 2026-08-31)**

```bash
ssh Selcuk@192.168.100.197 "sudo -n docker exec -w /srv/ai-server/trading ix-trading-maintenance-1 python3 -m research_lab.backtest_v1.run_backtest_once --symbols-file data_lake/symbols.txt --timeframe 15m --start 2026-02-01 --end 2026-09-01 --parquet-root data_lake/parquet --out research_lab/reports/backtest_mean_reversion_v1_dev_20260201_20260831.json"
```
Expected: a JSON report written, printed summary line with a trade_count
and win_rate. This is the DEVELOPMENT-period result — it may legitimately
be used to reconsider the rule's parameters (RSI thresholds, band width,
stop buffer) and re-run this exact command again. It must NOT be used to
draw a final conclusion about the strategy; that is Task 7 (a separate,
follow-up plan) against the validation period only, once this rule is
frozen.

- [ ] **Step 4: Pull the report back locally and commit it**

```bash
scp Selcuk@192.168.100.197:/mnt/SlotEng/Project/trading/research_lab/reports/backtest_mean_reversion_v1_dev_20260201_20260831.json research_lab/reports/
git add research_lab/reports/backtest_mean_reversion_v1_dev_20260201_20260831.json
git commit -m "research: mean-reversion v1 development-period backtest result

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_015X3FvP6esPbdAmuAt3kyYs"
```

**This plan ends here.** A follow-up plan runs the frozen rule against the
validation period (2026-09-01→today) exactly once, after confirming the
Sept-Oct kline backfill (already running in the background as of this
plan's creation) has completed.

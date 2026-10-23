from __future__ import annotations

import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


PERIODS_PER_YEAR = 8760
BAR_MS = 3_600_000


@dataclass(frozen=True)
class Variant:
    name: str
    train_days: int
    test_days: int


def load_klines(root: Path, symbol: str, as_of_ms: int | None = None) -> pd.DataFrame:
    import pyarrow.parquet as pq

    if as_of_ms is None:
        as_of_ms = time.time_ns() // 1_000_000
    paths = sorted(root.glob(f"symbol={symbol}/timeframe=1h/year=*/month=*/data.parquet"))
    if not paths:
        raise FileNotFoundError(f"no 1h parquet files for {symbol} under {root}")
    frames = [pq.ParquetFile(path).read().to_pandas() for path in paths]
    frame = pd.concat(frames, ignore_index=True)
    required = {"open_time", "close_time", "close"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"{symbol} missing columns: {sorted(missing)}")
    frame = frame.sort_values("open_time").drop_duplicates("open_time", keep="last")
    frame = frame.loc[frame["close_time"].astype("int64") <= as_of_ms]
    frame = frame[["open_time", "close_time", "close"]].copy().reset_index(drop=True)
    frame["open_time"] = frame["open_time"].astype("int64")
    frame["close_time"] = frame["close_time"].astype("int64")
    frame["close"] = pd.to_numeric(frame["close"], errors="raise").astype(float)
    gap_break = frame["open_time"].diff().ne(BAR_MS)
    block_id = gap_break.cumsum()
    sizes = frame.groupby(block_id, sort=False).size()
    selected_id = int(sizes.idxmax())
    original_rows = len(frame)
    gap_count = max(0, len(sizes) - 1)
    frame = frame.loc[block_id == selected_id].reset_index(drop=True)
    frame.attrs["gap_count"] = gap_count
    frame.attrs["discarded_rows"] = original_rows - len(frame)
    frame.attrs["gap_policy"] = "longest_contiguous_1h_block"
    return frame


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def candidate_returns(close: pd.Series, fast: int, slow: int, cost: float) -> pd.DataFrame:
    signal = pd.Series(np.where(ema(close, fast) >= ema(close, slow), 1.0, -1.0), index=close.index)
    position = signal.shift(1)
    asset_return = np.log(close / close.shift(1))
    turnover = position.diff().abs().fillna(position.abs())
    gross = position * asset_return
    net = gross - cost * turnover
    return pd.DataFrame({
        "signal": signal,
        "position": position,
        "asset_log_return": asset_return,
        "turnover": turnover,
        "gross_log_return": gross,
        "net_log_return": net,
    })


def annualized_sharpe(values: Iterable[float]) -> float:
    series = pd.Series(values, dtype=float).dropna()
    if len(series) < 2:
        return float("-inf")
    std = float(series.std(ddof=1))
    if std == 0.0 or not math.isfinite(std):
        return float("-inf")
    return float(series.mean() / std * math.sqrt(PERIODS_PER_YEAR))


def select_pair(
    close: pd.Series,
    fast_periods: Iterable[int],
    slow_periods: Iterable[int],
    cost: float,
) -> tuple[int, int, float]:
    ranked: list[tuple[float, int, int]] = []
    for fast in sorted(fast_periods):
        for slow in sorted(slow_periods):
            result = candidate_returns(close.reset_index(drop=True), fast, slow, cost)
            ranked.append((annualized_sharpe(result["net_log_return"]), fast, slow))
    ranked.sort(key=lambda item: (-item[0], item[1], item[2]))
    score, fast, slow = ranked[0]
    return fast, slow, score


def run_walk_forward(
    frame: pd.DataFrame,
    variant: Variant,
    fast_periods: Iterable[int],
    slow_periods: Iterable[int],
    cost: float,
) -> tuple[pd.DataFrame, list[dict]]:
    train_bars = variant.train_days * 24
    test_bars = variant.test_days * 24
    segment_bars = train_bars + test_bars
    outputs: list[pd.DataFrame] = []
    decisions: list[dict] = []
    previous_position = 0.0

    for start in range(0, len(frame) - segment_bars + 1, segment_bars):
        train = frame.iloc[start : start + train_bars].copy()
        test = frame.iloc[start + train_bars : start + segment_bars].copy()
        fast, slow, train_sharpe = select_pair(train["close"], fast_periods, slow_periods, cost)

        # Preserve EMA state through train, but expose only subsequent test returns.
        segment = pd.concat([train, test], ignore_index=True)
        result = candidate_returns(segment["close"], fast, slow, cost)
        test_result = result.iloc[train_bars:].copy().reset_index(drop=True)
        test_meta = test.reset_index(drop=True)

        first_position = float(test_result.loc[0, "position"])
        test_result.loc[0, "turnover"] = abs(first_position - previous_position)
        test_result.loc[0, "net_log_return"] = (
            test_result.loc[0, "gross_log_return"] - cost * test_result.loc[0, "turnover"]
        )
        previous_position = float(test_result["position"].iloc[-1])
        test_result.insert(0, "close_time", test_meta["close_time"])
        test_result.insert(0, "open_time", test_meta["open_time"])
        test_result["fast"] = fast
        test_result["slow"] = slow
        outputs.append(test_result)
        decisions.append({
            "segment": len(decisions),
            "train_start_ms": int(train["open_time"].iloc[0]),
            "train_end_ms": int(train["close_time"].iloc[-1]),
            "test_start_ms": int(test["open_time"].iloc[0]),
            "test_end_ms": int(test["close_time"].iloc[-1]),
            "fast": fast,
            "slow": slow,
            "train_annualized_sharpe": train_sharpe,
        })

    if not outputs:
        raise ValueError(f"insufficient bars for {variant.name}: {len(frame)} < {segment_bars}")
    return pd.concat(outputs, ignore_index=True), decisions


def summarize(result: pd.DataFrame) -> dict:
    net = result["net_log_return"].dropna()
    gross = result["gross_log_return"].dropna()
    equity = np.exp(net.cumsum())
    drawdown = equity / equity.cummax() - 1.0
    turnover = float(result["turnover"].fillna(0).sum())
    return {
        "bars": int(len(net)),
        "gross_log_return": float(gross.sum()),
        "net_log_return": float(net.sum()),
        "gross_compounded_return": float(math.exp(gross.sum()) - 1.0),
        "net_compounded_return": float(math.exp(net.sum()) - 1.0),
        "annualized_sharpe": annualized_sharpe(net),
        "max_drawdown": float(drawdown.min()),
        "turnover_units": turnover,
        "reversal_count": int((result["turnover"] == 2.0).sum()),
        "cost_log_return": float(turnover * 0.001),
    }

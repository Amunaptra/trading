from __future__ import annotations

import math
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


TF_MS = {"5m": 300_000, "15m": 900_000}


@dataclass(frozen=True)
class CostMode:
    name: str
    fee_per_side: float
    adverse_price_per_side: float


SOURCE_COST = CostMode("source_cost", 0.0007, 0.0)
CONSERVATIVE_COST = CostMode("conservative_cost", 0.0005, 0.0008)


def load_klines(root: Path, symbol: str, timeframe: str, as_of_ms: int | None = None) -> pd.DataFrame:
    import pyarrow.parquet as pq

    if as_of_ms is None:
        as_of_ms = time.time_ns() // 1_000_000
    paths = sorted(root.glob(f"symbol={symbol}/timeframe={timeframe}/year=*/month=*/data.parquet"))
    if not paths:
        raise FileNotFoundError(f"no {timeframe} parquet for {symbol} under {root}")
    cols = ["open_time", "close_time", "open", "high", "low", "close", "volume"]
    frames = [pq.ParquetFile(path).read(columns=cols).to_pandas() for path in paths]
    frame = pd.concat(frames, ignore_index=True)
    frame = frame.sort_values("open_time").drop_duplicates("open_time", keep="last")
    frame = frame.loc[frame["close_time"].astype("int64") <= as_of_ms].copy()
    for col in ["open", "high", "low", "close", "volume"]:
        frame[col] = pd.to_numeric(frame[col], errors="raise").astype(float)
    frame["open_time"] = frame["open_time"].astype("int64")
    frame["close_time"] = frame["close_time"].astype("int64")
    step = TF_MS[timeframe]
    block = frame["open_time"].diff().ne(step).cumsum()
    sizes = frame.groupby(block, sort=False).size()
    selected = int(sizes.idxmax())
    original_rows = len(frame)
    frame = frame.loc[block == selected].reset_index(drop=True)
    frame.attrs.update({
        "timeframe": timeframe,
        "source_files": len(paths),
        "gap_count": max(0, len(sizes) - 1),
        "discarded_rows": original_rows - len(frame),
        "gap_policy": "longest_contiguous_block",
    })
    return frame


def rma(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(alpha=1.0 / length, min_periods=length, adjust=True).mean()


def atr(frame: pd.DataFrame, length: int) -> pd.Series:
    prev_close = frame["close"].shift(1)
    true_range = pd.concat([
        frame["high"] - frame["low"],
        (frame["high"] - prev_close).abs(),
        (frame["low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    return rma(true_range, length)


def daily_regime(frame_15m: pd.DataFrame, length: int = 20) -> pd.DataFrame:
    f = frame_15m.copy()
    f.index = pd.to_datetime(f["open_time"], unit="ms", utc=True)
    daily = f.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    up = daily["high"].diff()
    down = -daily["low"].diff()
    pos = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=daily.index)
    neg = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=daily.index)
    prev_close = daily["close"].shift(1)
    tr = pd.concat([
        daily["high"] - daily["low"],
        (daily["high"] - prev_close).abs(),
        (daily["low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    atr_daily = rma(tr, length)
    dmp = 100.0 * rma(pos, length) / atr_daily
    dmn = 100.0 * rma(neg, length) / atr_daily
    out = pd.DataFrame({"dmp": dmp, "dmn": dmn})
    out["bull"] = out["dmp"] > out["dmn"]
    return out


def build_decisions(frame_15m: pd.DataFrame) -> pd.DataFrame:
    f = frame_15m.copy()
    f["atr"] = atr(f, 45)
    f["decision_ts"] = pd.to_datetime(f["close_time"] + 1, unit="ms", utc=True)
    source_clock = f["decision_ts"] - pd.Timedelta(minutes=15)
    f["hour_boundary_ms"] = source_clock.dt.floor("1h").map(lambda ts: int(ts.timestamp() * 1000))
    close_by_end = dict(zip((f["close_time"] + 1).astype("int64"), f["close"]))
    f["hour_anchor"] = f["hour_boundary_ms"].map(close_by_end)
    regimes = daily_regime(f)
    prior_day = f["decision_ts"].dt.floor("1D") - pd.Timedelta(days=1)
    f["bull"] = prior_day.map(regimes["bull"])
    f["trigger"] = (f["bull"] == True) & (f["close"] > f["hour_anchor"] + 2.35 * f["atr"])
    return f


def _apply_cost(entry: float, exit_: float, mode: CostMode) -> float:
    entry_fill = entry * (1.0 + mode.adverse_price_per_side)
    exit_fill = exit_ * (1.0 - mode.adverse_price_per_side)
    gross_cash = exit_fill - entry_fill
    fees = entry_fill * mode.fee_per_side + exit_fill * mode.fee_per_side
    return (gross_cash - fees) / entry_fill


def simulate(frame_15m: pd.DataFrame, frame_5m: pd.DataFrame) -> tuple[list[dict], dict]:
    decisions = build_decisions(frame_15m)
    start_ms = int(frame_15m["open_time"].iloc[0])
    end_ms = int(frame_15m["close_time"].iloc[-1])
    f5 = frame_5m.loc[(frame_5m["open_time"] >= start_ms) & (frame_5m["close_time"] <= end_ms)].reset_index(drop=True)
    by_interval = {int(ts): g for ts, g in f5.groupby((f5["open_time"] // 900_000) * 900_000, sort=False)}
    trades: list[dict] = []
    position: dict | None = None
    signals = 0

    for _, row in decisions.iterrows():
        interval = by_interval.get(int(row["open_time"]))
        if position is not None and interval is not None:
            for _, bar in interval.iterrows():
                if int(bar["open_time"]) < position["entry_time_ms"]:
                    continue
                position["mfe"] = max(position["mfe"], float(bar["high"]) / position["entry_ref"] - 1.0)
                position["mae"] = min(position["mae"], float(bar["low"]) / position["entry_ref"] - 1.0)
                active_stop = position["initial_stop"]
                if position["trail_active"]:
                    position["high_water"] = max(position["high_water"], float(bar["high"]))
                    active_stop = max(active_stop, position["high_water"] * 0.99)
                if float(bar["low"]) <= active_stop:
                    exit_ref = active_stop
                    position.update({
                        "exit_time_ms": int(bar["close_time"]),
                        "exit_ref": exit_ref,
                        "exit_reason": "trailing_stop" if position["trail_active"] else "initial_stop",
                    })
                    position["gross_return"] = exit_ref / position["entry_ref"] - 1.0
                    position["source_cost_return"] = _apply_cost(position["entry_ref"], exit_ref, SOURCE_COST)
                    position["conservative_return"] = _apply_cost(position["entry_ref"], exit_ref, CONSERVATIVE_COST)
                    trades.append(position)
                    position = None
                    break

        if position is not None and (not position["trail_active"]) and float(row["close"]) >= position["entry_ref"] * 1.03:
            position["trail_active"] = True
            position["high_water"] = float(row["close"])

        if position is None and bool(row["trigger"]):
            signals += 1
            next_rows = f5.loc[f5["open_time"] > int(row["close_time"])]
            if not next_rows.empty:
                entry_bar = next_rows.iloc[0]
                entry = float(entry_bar["open"])
                position = {
                    "signal_time_ms": int(row["close_time"]),
                    "entry_time_ms": int(entry_bar["open_time"]),
                    "entry_ref": entry,
                    "initial_stop": entry * 0.95,
                    "trail_active": False,
                    "high_water": entry,
                    "mfe": 0.0,
                    "mae": 0.0,
                }

    if position is not None:
        exit_ref = float(f5["close"].iloc[-1])
        position.update({"exit_time_ms": int(f5["close_time"].iloc[-1]), "exit_ref": exit_ref, "exit_reason": "end_of_data"})
        position["gross_return"] = exit_ref / position["entry_ref"] - 1.0
        position["source_cost_return"] = _apply_cost(position["entry_ref"], exit_ref, SOURCE_COST)
        position["conservative_return"] = _apply_cost(position["entry_ref"], exit_ref, CONSERVATIVE_COST)
        trades.append(position)

    return trades, {"signals": signals, "decision_rows": len(decisions), "protection_rows": len(f5)}


def summarize(trades: list[dict], field: str) -> dict:
    values = pd.Series([float(t[field]) for t in trades], dtype=float)
    wins = values[values > 0]
    losses = values[values < 0]
    equity = (1.0 + values).cumprod()
    drawdown = equity / equity.cummax() - 1.0
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) else math.inf
    return {
        "closed_trades": int(len(values)),
        "wins": int((values > 0).sum()),
        "losses": int((values < 0).sum()),
        "win_rate": float((values > 0).mean()) if len(values) else 0.0,
        "expectancy": float(values.mean()) if len(values) else 0.0,
        "compounded_return": float(equity.iloc[-1] - 1.0) if len(values) else 0.0,
        "profit_factor": pf,
        "max_drawdown": float(drawdown.min()) if len(values) else 0.0,
        "median_mfe": float(pd.Series([t["mfe"] for t in trades]).median()) if trades else 0.0,
        "median_mae": float(pd.Series([t["mae"] for t in trades]).median()) if trades else 0.0,
    }

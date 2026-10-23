from __future__ import annotations

import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd


KLINE_COLUMNS = (
    "open_time", "open", "high", "low", "close", "volume", "close_time",
    "quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore",
)


def _ms(value: str) -> int:
    return int(datetime.fromisoformat(value).astimezone(timezone.utc).timestamp() * 1000)


def _read_single_csv_zip(path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(path) as archive:
        members = [item for item in archive.infolist() if not item.is_dir()]
        if len(members) != 1:
            raise ValueError(f"expected one CSV in {path}")
        with archive.open(members[0]) as handle:
            return pd.read_csv(io.BytesIO(handle.read()))


def load_monthly_1h(
    root: Path,
    symbol: str,
    *,
    start_inclusive: str,
    end_exclusive: str,
) -> pd.DataFrame:
    base = root / "data_lake/raw/binance_um/monthly/klines" / symbol / "1h"
    frames = [_read_single_csv_zip(path) for path in sorted(base.glob(f"{symbol}-1h-*.zip"))]
    if not frames:
        raise RuntimeError(f"no monthly 1h archives for {symbol}")
    frame = pd.concat(frames, ignore_index=True)
    if tuple(frame.columns) != KLINE_COLUMNS:
        raise ValueError(f"unexpected kline columns for {symbol}: {tuple(frame.columns)}")
    for name in ("open_time", "close_time"):
        frame[name] = pd.to_numeric(frame[name], errors="raise").astype("int64")
    for name in ("open", "high", "low", "close", "volume", "quote_volume"):
        frame[name] = pd.to_numeric(frame[name], errors="raise").astype("float64")
    start_ms, end_ms = _ms(start_inclusive), _ms(end_exclusive)
    frame = frame[(frame["open_time"] >= start_ms) & (frame["open_time"] < end_ms)].copy()
    frame = frame.sort_values("open_time").reset_index(drop=True)
    if frame["open_time"].duplicated().any():
        raise ValueError(f"duplicate 1h open_time for {symbol}")
    expected = np.arange(start_ms, end_ms, 3_600_000, dtype="int64")
    actual = frame["open_time"].to_numpy(dtype="int64")
    if not np.array_equal(actual, expected):
        missing = np.setdiff1d(expected, actual)
        raise ValueError(f"non-contiguous 1h history for {symbol}; missing={missing[:5].tolist()}")
    if not bool((frame["close_time"] == frame["open_time"] + 3_600_000 - 1).all()):
        raise ValueError(f"invalid close_time for {symbol}")
    frame["symbol"] = symbol
    frame["timeframe"] = "1h"
    return frame


def derive_closed_4h(one_hour: pd.DataFrame) -> pd.DataFrame:
    if one_hour.empty:
        return one_hour.copy()
    frame = one_hour.sort_values("open_time").copy()
    if int(frame.iloc[0]["open_time"]) % 14_400_000 != 0:
        raise ValueError("1h history must start on a UTC 4h boundary")
    group = frame["open_time"] // 14_400_000
    counts = frame.groupby(group, sort=True).size()
    if not bool((counts == 4).all()):
        raise ValueError("cannot derive closed 4h bars from incomplete groups")
    aggregated = frame.groupby(group, sort=True).agg(
        open_time=("open_time", "first"),
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
        close_time=("close_time", "last"),
        quote_volume=("quote_volume", "sum"),
    ).reset_index(drop=True)
    aggregated["symbol"] = str(frame.iloc[0].get("symbol", ""))
    aggregated["timeframe"] = "4h"
    return aggregated


def load_monthly_funding(
    root: Path,
    symbol: str,
    *,
    start_inclusive: str,
    end_exclusive: str,
) -> pd.DataFrame:
    base = root / "data_lake/raw/binance_um/monthly/fundingRate" / symbol
    frames = [_read_single_csv_zip(path) for path in sorted(base.glob(f"{symbol}-fundingRate-*.zip"))]
    if not frames:
        raise RuntimeError(f"no monthly funding archives for {symbol}")
    frame = pd.concat(frames, ignore_index=True)
    required = ("calc_time", "funding_interval_hours", "last_funding_rate")
    if tuple(frame.columns) != required:
        raise ValueError(f"unexpected funding columns for {symbol}")
    frame["timestamp"] = pd.to_numeric(frame["calc_time"], errors="raise").astype("int64")
    frame["funding_interval_hours"] = pd.to_numeric(frame["funding_interval_hours"], errors="raise").astype("int64")
    frame["funding_rate"] = pd.to_numeric(frame["last_funding_rate"], errors="raise").astype("float64")
    start_ms, end_ms = _ms(start_inclusive), _ms(end_exclusive)
    frame = frame[(frame["timestamp"] >= start_ms) & (frame["timestamp"] < end_ms)].copy()
    frame = frame.sort_values("timestamp").reset_index(drop=True)
    if frame["timestamp"].duplicated().any() or not bool((frame["timestamp"].diff().dropna() > 0).all()):
        raise ValueError(f"duplicate or unordered funding for {symbol}")
    frame["symbol"] = symbol
    return frame[["timestamp", "funding_rate", "funding_interval_hours", "symbol"]]

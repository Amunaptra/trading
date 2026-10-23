from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pandas as pd

from . import MIN_CROSS_SECTION_SYMBOLS, TIMEFRAMES


OI_MAX_ASOF_AGE_MS = 30 * 60 * 1000
FUNDING_MAX_ASOF_AGE_MS = 9 * 60 * 60 * 1000
ROLLING_BETA_BARS = 60
MIN_BETA_BARS = 40
ROLLING_Z_BARS = 48
POSITIONING_Z_EVENTS = 30


def _rolling_zscore(
    values: pd.Series,
    window: int,
    minimum: int,
) -> pd.Series:
    prior = values.shift(1)
    mean = prior.rolling(window, min_periods=minimum).mean()
    std = prior.rolling(window, min_periods=minimum).std(ddof=0)
    return (values - mean) / std.replace(0.0, np.nan)


def _align_btc(
    bars: pd.DataFrame,
    btc_bars: pd.DataFrame,
    timeframe: str,
) -> pd.DataFrame:
    contract = TIMEFRAMES[timeframe]
    btc = btc_bars.sort_values("close_time").drop_duplicates("close_time").copy()
    btc["btc_regular_13"] = _regular_bars(
        btc["open_time"],
        contract.bar_ms,
        13,
    )
    btc["btc_regular_62"] = _regular_bars(
        btc["open_time"],
        contract.bar_ms,
        62,
    )
    btc["btc_log_return_1"] = np.log(btc["close"] / btc["close"].shift(1))
    btc["btc_return_12"] = np.log(btc["close"] / btc["close"].shift(12))
    btc["btc_source_close_time"] = btc["close_time"]
    btc = btc[
        [
            "close_time",
            "btc_source_close_time",
            "btc_regular_13",
            "btc_regular_62",
            "close",
            "btc_log_return_1",
            "btc_return_12",
        ]
    ].rename(columns={"close": "btc_close"})
    aligned = pd.merge_asof(
        bars.sort_values("close_time"),
        btc,
        on="close_time",
        direction="backward",
        tolerance=contract.bar_ms,
    )
    aligned["btc_exact_bar"] = aligned["btc_source_close_time"].eq(
        aligned["close_time"]
    )
    return aligned


def _regular_bars(
    open_time: pd.Series,
    bar_ms: int,
    bars: int,
) -> pd.Series:
    if bars < 2:
        raise ValueError("regularity window must contain at least two bars")
    regular_gap = open_time.diff().eq(bar_ms)
    return (
        regular_gap.rolling(bars - 1, min_periods=bars - 1)
        .sum()
        .eq(bars - 1)
    )


def _native_oi_features(oi: pd.DataFrame) -> pd.DataFrame:
    frame = oi.sort_values("timestamp").drop_duplicates("timestamp", keep="last").copy()
    frame["oi_regular_6h"] = _regular_bars(
        frame["timestamp"],
        15 * 60 * 1000,
        25,
    )
    frame["oi_change_6h"] = np.log(
        frame["open_interest"] / frame["open_interest"].shift(24)
    )
    frame["oi_change_6h_z30"] = _rolling_zscore(
        frame["oi_change_6h"],
        POSITIONING_Z_EVENTS,
        20,
    )
    return frame[
        [
            "timestamp",
            "open_interest",
            "oi_change_6h",
            "oi_change_6h_z30",
            "oi_regular_6h",
        ]
    ]


def _native_funding_features(funding: pd.DataFrame) -> pd.DataFrame:
    frame = (
        funding.sort_values("timestamp")
        .drop_duplicates("timestamp", keep="last")
        .copy()
    )
    frame["funding_z30"] = _rolling_zscore(
        frame["funding_rate"],
        POSITIONING_Z_EVENTS,
        20,
    )
    return frame[["timestamp", "funding_rate", "funding_z30"]]


def build_symbol_features(
    symbol: str,
    timeframe: str,
    raw_bars: pd.DataFrame,
    btc_bars: pd.DataFrame,
    oi: pd.DataFrame,
    funding: pd.DataFrame,
    membership_start_ms: int,
) -> pd.DataFrame:
    contract = TIMEFRAMES[timeframe]
    bars = (
        raw_bars.sort_values(["open_time", "close_time"])
        .drop_duplicates("open_time", keep="last")
        .reset_index(drop=True)
        .copy()
    )
    if bars.empty:
        return bars
    bars["symbol"] = symbol
    bars["timeframe"] = timeframe
    bars["decision_time"] = bars["close_time"].astype("int64")
    bars["log_return_1"] = np.log(bars["close"] / bars["close"].shift(1))
    for lookback in (4, 12, 24):
        bars[f"return_{lookback}"] = np.log(
            bars["close"] / bars["close"].shift(lookback)
        )
    bars["ema50"] = bars["close"].ewm(
        span=50,
        adjust=False,
        min_periods=50,
    ).mean()
    bars["distance_ema50"] = bars["close"] / bars["ema50"] - 1.0
    previous_close = bars["close"].shift(1)
    true_range = pd.concat(
        [
            bars["high"] - bars["low"],
            (bars["high"] - previous_close).abs(),
            (bars["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    bars["atr14"] = true_range.rolling(14, min_periods=14).mean()
    bars["atr_pct14"] = bars["atr14"] / bars["close"]
    bars["realized_vol24"] = bars["log_return_1"].rolling(
        24,
        min_periods=24,
    ).std(ddof=0)
    bars["range_expansion"] = (
        (bars["high"] - bars["low"])
        / true_range.shift(1)
        .rolling(24, min_periods=20)
        .median()
        .replace(0.0, np.nan)
    )
    bars["quote_volume_log"] = np.log1p(bars["quote_volume"].clip(lower=0.0))
    bars["quote_volume_z48"] = _rolling_zscore(
        bars["quote_volume_log"],
        ROLLING_Z_BARS,
        32,
    )
    bars["trade_count_z48"] = _rolling_zscore(
        np.log1p(bars["trade_count"].clip(lower=0.0)),
        ROLLING_Z_BARS,
        32,
    )
    bars["taker_imbalance"] = np.where(
        bars["quote_volume"] > 0,
        2.0 * bars["taker_buy_quote"] / bars["quote_volume"] - 1.0,
        np.nan,
    )
    bars["taker_imbalance"] = bars["taker_imbalance"].clip(-1.0, 1.0)
    bars["taker_imbalance_change"] = bars["taker_imbalance"] - bars[
        "taker_imbalance"
    ].shift(4)
    bars["new_high_24"] = bars["high"] >= bars["high"].shift(1).rolling(
        24,
        min_periods=24,
    ).max()
    bars["new_low_24"] = bars["low"] <= bars["low"].shift(1).rolling(
        24,
        min_periods=24,
    ).min()
    for regular_window in (5, 25, 26, 49, 62):
        bars[f"regular_{regular_window}"] = _regular_bars(
            bars["open_time"],
            contract.bar_ms,
            regular_window,
        )

    bars = _align_btc(bars, btc_bars, timeframe)
    bars["relative_btc_12"] = bars["return_12"] - bars["btc_return_12"]
    prior_symbol = bars["log_return_1"].shift(1)
    prior_btc = bars["btc_log_return_1"].shift(1)
    covariance = prior_symbol.rolling(
        ROLLING_BETA_BARS,
        min_periods=MIN_BETA_BARS,
    ).cov(prior_btc, ddof=0)
    variance = prior_btc.rolling(
        ROLLING_BETA_BARS,
        min_periods=MIN_BETA_BARS,
    ).var(ddof=0)
    bars["btc_beta60"] = covariance / variance.replace(0.0, np.nan)
    bars["btc_residual_1"] = (
        bars["log_return_1"] - bars["btc_beta60"] * bars["btc_log_return_1"]
    )

    if not oi.empty:
        oi_features = _native_oi_features(oi)
        bars = pd.merge_asof(
            bars.sort_values("decision_time"),
            oi_features,
            left_on="decision_time",
            right_on="timestamp",
            direction="backward",
            tolerance=OI_MAX_ASOF_AGE_MS,
        ).rename(columns={"timestamp": "oi_asof_timestamp"})
        bars["oi_asof_age_ms"] = (
            bars["decision_time"] - bars["oi_asof_timestamp"]
        )
    else:
        for column in (
            "open_interest",
            "oi_change_6h",
            "oi_change_6h_z30",
            "oi_regular_6h",
            "oi_asof_timestamp",
            "oi_asof_age_ms",
        ):
            bars[column] = np.nan

    if not funding.empty:
        funding_features = _native_funding_features(funding)
        bars = pd.merge_asof(
            bars.sort_values("decision_time"),
            funding_features,
            left_on="decision_time",
            right_on="timestamp",
            direction="backward",
            tolerance=FUNDING_MAX_ASOF_AGE_MS,
        ).rename(columns={"timestamp": "funding_asof_timestamp"})
        bars["funding_asof_age_ms"] = (
            bars["decision_time"] - bars["funding_asof_timestamp"]
        )
    else:
        for column in (
            "funding_rate",
            "funding_z30",
            "funding_asof_timestamp",
            "funding_asof_age_ms",
        ):
            bars[column] = np.nan

    bars["membership_eligible"] = bars["decision_time"] >= membership_start_ms
    return bars.reset_index(drop=True)


RANK_FEATURES = [
    "return_4",
    "return_12",
    "return_24",
    "multi_horizon_momentum",
    "relative_btc_12",
    "btc_residual_1",
    "quote_volume_log",
    "quote_volume_z48",
    "trade_count_z48",
    "taker_imbalance",
    "taker_imbalance_change",
    "atr_pct14",
    "realized_vol24",
    "range_expansion",
    "oi_change_6h_z30",
]


def _winsorized_rank(series: pd.Series) -> pd.Series:
    defined = series.dropna().astype("float64")
    if len(defined) < MIN_CROSS_SECTION_SYMBOLS:
        return pd.Series(np.nan, index=series.index, dtype="float64")
    low = float(defined.quantile(0.01, interpolation="linear"))
    high = float(defined.quantile(0.99, interpolation="linear"))
    clipped = series.astype("float64").clip(lower=low, upper=high)
    average_rank = clipped.rank(method="average")
    count = float(len(defined))
    return 2.0 * (average_rank - (count + 1.0) / 2.0) / (count - 1.0)


def build_cross_section_panel(
    symbol_frames: Mapping[str, pd.DataFrame],
) -> tuple[pd.DataFrame, pd.DataFrame, list[dict[str, int | str]]]:
    frames = [frame for frame in symbol_frames.values() if not frame.empty]
    if not frames:
        return pd.DataFrame(), pd.DataFrame(), []
    panel = pd.concat(frames, ignore_index=True)
    panel = panel[panel["membership_eligible"]].copy()
    counts = panel.groupby("decision_time")["symbol"].transform("nunique")
    panel["cross_section_symbol_count"] = counts
    capacity = (
        panel.groupby("decision_time", sort=True)["symbol"]
        .nunique()
        .reset_index(name="symbols")
    )
    capacity_exclusions = [
        {
            "decision_time": int(row["decision_time"]),
            "symbols": int(row["symbols"]),
            "reason": "universe_capacity_insufficient",
        }
        for _, row in capacity[
            capacity["symbols"] < MIN_CROSS_SECTION_SYMBOLS
        ].iterrows()
    ]
    panel = panel[counts >= MIN_CROSS_SECTION_SYMBOLS].copy()
    panel["universe_median_return_12"] = panel.groupby("decision_time")[
        "return_12"
    ].transform("median")
    panel["relative_universe_12"] = (
        panel["return_12"] - panel["universe_median_return_12"]
    )
    panel["multi_horizon_momentum"] = panel[
        ["return_4", "return_12", "return_24"]
    ].mean(axis=1, skipna=False)
    for feature in [*RANK_FEATURES, "relative_universe_12"]:
        panel[f"{feature}_rank"] = panel.groupby("decision_time")[feature].transform(
            _winsorized_rank
        )

    grouped = panel.groupby("decision_time", sort=True)
    breadth = grouped.agg(
        symbols=("symbol", "nunique"),
        advance_pct=("log_return_1", lambda values: float((values > 0).mean())),
        above_ema50_pct=("distance_ema50", lambda values: float((values > 0).mean())),
        return_dispersion=("log_return_1", lambda values: float(values.std(ddof=0))),
        quote_volume_total=("quote_volume", "sum"),
        new_high_24_pct=("new_high_24", "mean"),
        new_low_24_pct=("new_low_24", "mean"),
    ).reset_index()
    breadth["breadth_net_advance"] = 2.0 * breadth["advance_pct"] - 1.0
    panel = panel.merge(breadth, on="decision_time", how="left", validate="many_to_one")
    return (
        panel.sort_values(["decision_time", "symbol"]).reset_index(drop=True),
        breadth,
        capacity_exclusions,
    )

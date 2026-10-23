from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .acquire_official_funding import DEFAULT_SYMBOLS, _atomic_write
from .development_replay import DEVELOPMENT_END, START
from .feature_engine import align_completed_4h, build_causal_features
from .historical_dataset import KLINE_COLUMNS, derive_closed_4h, load_monthly_1h, load_monthly_funding
from .market_context_v0 import classify_market_context


HYPOTHESIS_ID = "HYP-ORDER-FLOW-PERSISTENCE-0004-V0"
SPEC_SHA256 = "442b95587f4aa3e08163cbcd4bc9d66d79a547d29b10fa4bbbf892af5cbb4473"
LOOKBACK_BUCKETS = 60 * 24 * 4
UPPER_QUANTILE = 0.90
LOWER_QUANTILE = 0.10
HOLD_BUCKETS = 4
BASE_COST_BPS = 26.0
STRESS_COST_BPS = 39.0
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 57_004


def load_monthly_15m(root: Path, symbol: str, *, start_inclusive: str, end_exclusive: str) -> pd.DataFrame:
    base = root / "data_lake/raw/binance_um/monthly/klines" / symbol / "15m"
    frames: list[pd.DataFrame] = []
    for path in sorted(base.glob(f"{symbol}-15m-*.zip")):
        with zipfile.ZipFile(path) as archive:
            members = [item for item in archive.infolist() if not item.is_dir()]
            if len(members) != 1:
                raise ValueError(f"expected one CSV in {path}")
            with archive.open(members[0]) as handle:
                frames.append(pd.read_csv(io.BytesIO(handle.read())))
    if not frames:
        raise RuntimeError(f"no monthly 15m archives for {symbol}")
    frame = pd.concat(frames, ignore_index=True)
    if tuple(frame.columns) != KLINE_COLUMNS:
        raise ValueError(f"unexpected 15m columns for {symbol}: {tuple(frame.columns)}")
    for name in ("open_time", "close_time", "count"):
        frame[name] = pd.to_numeric(frame[name], errors="raise").astype("int64")
    numeric = ("open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume", "taker_buy_quote_volume")
    for name in numeric:
        frame[name] = pd.to_numeric(frame[name], errors="raise").astype("float64")
    start_ms = int(pd.Timestamp(start_inclusive).timestamp() * 1000)
    end_ms = int(pd.Timestamp(end_exclusive).timestamp() * 1000)
    frame = frame[(frame["open_time"] >= start_ms) & (frame["open_time"] < end_ms)].copy()
    frame = frame.sort_values("open_time").reset_index(drop=True)
    expected = np.arange(start_ms, end_ms, 900_000, dtype="int64")
    if not np.array_equal(frame["open_time"].to_numpy(dtype="int64"), expected):
        raise ValueError(f"non-contiguous 15m history for {symbol}")
    if not bool((frame["close_time"] == frame["open_time"] + 899_999).all()):
        raise ValueError(f"invalid 15m close_time for {symbol}")
    if bool((frame["taker_buy_quote_volume"] > frame["quote_volume"]).any()):
        raise ValueError(f"invalid taker-buy quote volume for {symbol}")
    frame["symbol"] = symbol
    return frame


def build_context_timeline(one_hour: pd.DataFrame, symbol: str) -> pd.DataFrame:
    one_features = build_causal_features(one_hour, "1h")
    four_features = build_causal_features(derive_closed_4h(one_hour), "4h")
    aligned = align_completed_4h(one_features, four_features)
    records = []
    for _, row in aligned.iterrows():
        context = classify_market_context(symbol, row)
        regime = (
            f"{context.trendiness_state}|{context.direction_state}|{context.volatility_state}"
            if context.valid
            else "UNAVAILABLE"
        )
        records.append({"context_time": context.decision_time, "market_context": regime})
    return pd.DataFrame(records).sort_values("context_time")


def build_flow_frame(
    bars: pd.DataFrame,
    context: pd.DataFrame | None = None,
    *,
    lookback_buckets: int = LOOKBACK_BUCKETS,
) -> pd.DataFrame:
    if lookback_buckets < 96:
        raise ValueError("lookback_buckets must be at least one day")
    frame = bars.sort_values("open_time").reset_index(drop=True).copy()
    total = frame["quote_volume"].replace(0.0, np.nan)
    buy = frame["taker_buy_quote_volume"]
    frame["ofi15"] = (2.0 * buy - total) / total
    historical = frame["ofi15"].shift(1)
    frame["ofi_q10"] = historical.rolling(lookback_buckets, min_periods=lookback_buckets).quantile(LOWER_QUANTILE)
    frame["ofi_q90"] = historical.rolling(lookback_buckets, min_periods=lookback_buckets).quantile(UPPER_QUANTILE)
    frame["current_return"] = frame["close"] / frame["open"] - 1.0
    if context is None or context.empty:
        frame["market_context"] = "UNAVAILABLE"
    else:
        frame = pd.merge_asof(
            frame.sort_values("close_time"),
            context.sort_values("context_time"),
            left_on="close_time",
            right_on="context_time",
            direction="backward",
            allow_exact_matches=True,
        ).sort_values("open_time").reset_index(drop=True)
        frame["market_context"] = frame["market_context"].fillna("UNAVAILABLE")
    return frame


def _funding_bps(
    frame: pd.DataFrame,
    funding: pd.DataFrame,
    *,
    entry_time: int,
    exit_time: int,
    entry_price: float,
    side: float,
) -> float:
    events = funding[(funding["timestamp"] > entry_time) & (funding["timestamp"] <= exit_time)]
    cashflow = 0.0
    close_times = frame["close_time"].to_numpy(dtype="int64")
    closes = frame["close"].to_numpy(dtype="float64")
    for event in events.itertuples(index=False):
        idx = int(np.searchsorted(close_times, int(event.timestamp), side="right") - 1)
        mark_ratio = closes[idx] / entry_price if idx >= 0 else 1.0
        cashflow += -side * float(event.funding_rate) * mark_ratio
    return cashflow * 10_000.0


def replay_symbol(symbol: str, frame: pd.DataFrame, funding: pd.DataFrame) -> list[dict[str, Any]]:
    episodes: list[dict[str, Any]] = []
    index = 0
    while index < len(frame) - HOLD_BUCKETS - 1:
        row = frame.iloc[index]
        ofi = row["ofi15"]
        lower = row["ofi_q10"]
        upper = row["ofi_q90"]
        if pd.isna(ofi) or pd.isna(lower) or pd.isna(upper):
            index += 1
            continue
        if float(ofi) >= float(upper):
            side = 1.0
        elif float(ofi) <= float(lower):
            side = -1.0
        else:
            index += 1
            continue
        entry_index = index + 1
        exit_index = entry_index + HOLD_BUCKETS
        entry = frame.iloc[entry_index]
        exit_row = frame.iloc[exit_index]
        entry_price = float(entry["open"])
        exit_price = float(exit_row["open"])
        gross_bps = side * (exit_price / entry_price - 1.0) * 10_000.0
        entry_time = int(entry["open_time"])
        exit_time = int(exit_row["open_time"])
        funding_bps = _funding_bps(
            frame,
            funding,
            entry_time=entry_time,
            exit_time=exit_time,
            entry_price=entry_price,
            side=side,
        )
        episodes.append({
            "symbol": symbol,
            "side": "LONG" if side > 0 else "SHORT",
            "decision_time": int(row["close_time"]),
            "entry_time": entry_time,
            "exit_time": exit_time,
            "ofi15": float(ofi),
            "current_return": float(row["current_return"]),
            "future_return": exit_price / entry_price - 1.0,
            "market_context": str(row["market_context"]),
            "gross_bps": gross_bps,
            "funding_bps": funding_bps,
            "net_base_bps": gross_bps - BASE_COST_BPS + funding_bps,
            "net_stress_bps": gross_bps - STRESS_COST_BPS + funding_bps,
        })
        index = exit_index
    return episodes


def _bootstrap_lcb(frame: pd.DataFrame) -> float | None:
    day = (frame["entry_time"] // 86_400_000).astype("int64")
    daily = frame.assign(day=day).groupby("day").agg(pnl=("net_base_bps", "sum"), count=("net_base_bps", "size"))
    calendar = np.arange(int(daily.index.min()), int(daily.index.max()) + 1, dtype="int64")
    daily = daily.reindex(calendar, fill_value=0.0)
    blocks = [daily.iloc[i : i + 7].to_numpy(dtype="float64") for i in range(0, len(daily), 7)]
    if len(blocks) < 8:
        return None
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    estimates = np.empty(BOOTSTRAP_RESAMPLES, dtype="float64")
    for idx in range(BOOTSTRAP_RESAMPLES):
        chosen = rng.integers(0, len(blocks), len(blocks))
        sample = np.concatenate([blocks[item] for item in chosen])[: len(daily)]
        count = float(sample[:, 1].sum())
        estimates[idx] = float(sample[:, 0].sum() / count) if count else 0.0
    return float(np.quantile(estimates, 0.025))


def _flow_regression(frame: pd.DataFrame) -> dict[str, float | None]:
    clean = frame[["future_return", "ofi15", "current_return"]].replace([np.inf, -np.inf], np.nan).dropna()
    if len(clean) < 20:
        return {"n": int(len(clean)), "ofi_coefficient_raw": None, "ofi_coefficient_controlling_current_return": None}
    y = clean["future_return"].to_numpy(dtype="float64")
    ofi = clean["ofi15"].to_numpy(dtype="float64")
    raw = np.linalg.lstsq(np.column_stack([np.ones(len(ofi)), ofi]), y, rcond=None)[0]
    controlled = np.linalg.lstsq(
        np.column_stack([np.ones(len(ofi)), ofi, clean["current_return"].to_numpy(dtype="float64")]),
        y,
        rcond=None,
    )[0]
    return {
        "n": int(len(clean)),
        "ofi_coefficient_raw": float(raw[1]),
        "ofi_coefficient_controlling_current_return": float(controlled[1]),
    }


def summarize(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    if not episodes:
        return {"episode_count": 0, "pass_coarse_prebuild": False}
    frame = pd.DataFrame(episodes)
    by_symbol = frame.groupby("symbol").agg(
        episodes=("net_base_bps", "size"),
        gross_expectancy_bps=("gross_bps", "mean"),
        net_base_expectancy_bps=("net_base_bps", "mean"),
        net_base_total_bps=("net_base_bps", "sum"),
    )
    required_symbols = by_symbol[by_symbol["episodes"] >= 75]
    gross_positive_symbols = int((required_symbols["gross_expectancy_bps"] > 0.0).sum())
    positive_symbol_total = float(by_symbol.loc[by_symbol["net_base_total_bps"] > 0, "net_base_total_bps"].sum())
    max_symbol_share = (
        float(by_symbol["net_base_total_bps"].max() / positive_symbol_total)
        if positive_symbol_total > 0
        else None
    )
    by_regime = frame.groupby("market_context")["net_base_bps"].sum()
    positive_regime_total = float(by_regime[by_regime > 0].sum())
    max_regime_share = float(by_regime.max() / positive_regime_total) if positive_regime_total > 0 else None
    lcb = _bootstrap_lcb(frame)
    regression = _flow_regression(frame)
    metrics: dict[str, Any] = {
        "episode_count": int(len(frame)),
        "symbols_with_75_events": int(len(required_symbols)),
        "gross_positive_symbols": gross_positive_symbols,
        "gross_expectancy_bps": float(frame["gross_bps"].mean()),
        "net_base_expectancy_bps": float(frame["net_base_bps"].mean()),
        "net_stress_expectancy_bps": float(frame["net_stress_bps"].mean()),
        "net_base_lcb95_bps": lcb,
        "max_positive_symbol_contribution": max_symbol_share,
        "max_positive_market_context_contribution": max_regime_share,
        "flow_regression": regression,
        "symbol_metrics": by_symbol.reset_index().to_dict(orient="records"),
    }
    metrics["gates"] = {
        "sample_total_1000": len(frame) >= 1000,
        "sample_8_symbols_75": len(required_symbols) >= 8,
        "gross_sign_7_symbols": gross_positive_symbols >= 7,
        "net_base_positive": metrics["net_base_expectancy_bps"] > 0.0,
        "net_stress_positive": metrics["net_stress_expectancy_bps"] > 0.0,
        "bootstrap_lcb95_positive": lcb is not None and lcb > 0.0,
        "symbol_concentration_lte_35pct": max_symbol_share is not None and max_symbol_share <= 0.35,
        "context_concentration_lte_60pct": max_regime_share is not None and max_regime_share <= 0.60,
        "controlled_ofi_coefficient_positive": (
            regression["ofi_coefficient_controlling_current_return"] is not None
            and regression["ofi_coefficient_controlling_current_return"] > 0.0
        ),
    }
    metrics["pass_coarse_prebuild"] = all(metrics["gates"].values())
    return metrics


def build_report(
    bars_15m: dict[str, pd.DataFrame],
    bars_1h: dict[str, pd.DataFrame],
    funding: dict[str, pd.DataFrame],
) -> dict[str, Any]:
    episodes: list[dict[str, Any]] = []
    for symbol in DEFAULT_SYMBOLS:
        context = build_context_timeline(bars_1h[symbol], symbol)
        frame = build_flow_frame(bars_15m[symbol], context)
        episodes.extend(replay_symbol(symbol, frame, funding[symbol]))
    metrics = summarize(episodes)
    controlled = metrics.get("flow_regression", {}).get("ofi_coefficient_controlling_current_return")
    if metrics.get("pass_coarse_prebuild"):
        verdict = "PASS_COARSE_PROXY_TO_PRIMARY_AGGTRADES"
    elif metrics.get("gross_expectancy_bps", 0.0) > 0.0 and (controlled is None or controlled <= 0.0):
        verdict = "FALSIFIED_LOCAL_CONTEMPORANEOUS_IMPACT_ONLY_COARSE_PROXY"
    else:
        verdict = "REJECT_COARSE_PROXY_PREBUILD_ECONOMICS"
    report: dict[str, Any] = {
        "schema_version": "order_flow_coarse_prebuild_v1",
        "hypothesis_id": HYPOTHESIS_ID,
        "spec_sha256": SPEC_SHA256,
        "data_role": "COARSE_DIAGNOSTIC_SOURCE_NOT_PRIMARY_AGGTRADES",
        "scope": {
            "start": START,
            "end_exclusive": DEVELOPMENT_END,
            "partition": "DEVELOPMENT_ONLY",
            "validation_read": False,
            "holdout_read": False,
            "symbols": list(DEFAULT_SYMBOLS),
        },
        "signal": {
            "bucket": "closed_15m",
            "lookback_buckets": LOOKBACK_BUCKETS,
            "quantiles": [LOWER_QUANTILE, UPPER_QUANTILE],
            "holding_buckets": HOLD_BUCKETS,
            "trial_count": 1,
        },
        "cost_model": {
            "contract": "CostModelV2",
            "evidence_quality": "ESTIMATED",
            "base_roundtrip_bps": BASE_COST_BPS,
            "stress_roundtrip_bps": STRESS_COST_BPS,
            "signed_funding": "point_in_time_mark_proxy",
        },
        "bootstrap": {"method": "whole_7_calendar_day_blocks", "resamples": BOOTSTRAP_RESAMPLES, "seed": BOOTSTRAP_SEED},
        "metrics": metrics,
        "episodes": episodes,
        "verdict": verdict,
        "runtime_authority": "NONE",
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":")).encode()
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Development-only coarse 15m order-flow prebuild")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    bars_15m: dict[str, pd.DataFrame] = {}
    bars_1h: dict[str, pd.DataFrame] = {}
    funding: dict[str, pd.DataFrame] = {}
    for symbol in DEFAULT_SYMBOLS:
        bars_15m[symbol] = load_monthly_15m(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
        bars_1h[symbol] = load_monthly_1h(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
        funding[symbol] = load_monthly_funding(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
    report = build_report(bars_15m, bars_1h, funding)
    _atomic_write(args.output, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({
        "output": str(args.output),
        "verdict": report["verdict"],
        "metrics": report["metrics"],
        "report_payload_sha256": report["report_payload_sha256"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

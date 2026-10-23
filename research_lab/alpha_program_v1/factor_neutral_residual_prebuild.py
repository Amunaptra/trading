from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .acquire_official_funding import DEFAULT_SYMBOLS, _atomic_write
from .development_replay import DEVELOPMENT_END, START
from .historical_dataset import load_monthly_1h, load_monthly_funding


HYPOTHESIS_ID = "HYP-FACTOR-NEUTRAL-RESIDUAL-0006-V0"
SPEC_SHA256 = "2d8f6cc51866c602a749fab55a89a10bf7dd906a2d86d7dde5f02666785ebde2"
BTC_SYMBOL = "BTCUSDT"
LOOKBACK_HOURS = 1_440
RESIDUAL_SUM_HOURS = 6
ENTRY_Z = 2.0
MAX_HOLD_HOURS = 12
BASE_LEG_COST_BPS = 26.0
STRESS_LEG_COST_BPS = 39.0
FEE_FLOOR_LEG_BPS = 10.0
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 57_006


def _required(frame: pd.DataFrame) -> None:
    required = {"open_time", "close_time", "open", "close"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"missing required columns: {sorted(missing)}")


def build_causal_residual_frame(
    alt: pd.DataFrame,
    btc: pd.DataFrame,
    *,
    lookback_hours: int = LOOKBACK_HOURS,
) -> pd.DataFrame:
    """Build a daily-refit BTC residual using strictly prior hourly returns."""

    _required(alt)
    _required(btc)
    if lookback_hours < 48:
        raise ValueError("lookback_hours must be at least 48")
    left = alt[["open_time", "close_time", "open", "close"]].rename(
        columns={"open": "alt_open", "close": "alt_close", "close_time": "alt_close_time"}
    )
    right = btc[["open_time", "close_time", "open", "close"]].rename(
        columns={"open": "btc_open", "close": "btc_close", "close_time": "btc_close_time"}
    )
    frame = left.merge(right, on="open_time", how="inner", validate="one_to_one")
    frame = frame.sort_values("open_time").reset_index(drop=True)
    if not (frame["alt_close_time"] == frame["btc_close_time"]).all():
        raise ValueError("alt and BTC close times are misaligned")
    frame["close_time"] = frame["alt_close_time"].astype("int64")
    frame["alt_return"] = np.log(frame["alt_close"] / frame["alt_close"].shift(1))
    frame["btc_return"] = np.log(frame["btc_close"] / frame["btc_close"].shift(1))
    frame["alpha"] = np.nan
    frame["beta"] = np.nan
    day = (frame["open_time"] // 86_400_000).astype("int64")
    for _, day_indexes in frame.groupby(day, sort=True).groups.items():
        first = int(min(day_indexes))
        history = frame.iloc[max(0, first - lookback_hours) : first][["alt_return", "btc_return"]].dropna()
        if len(history) < lookback_hours:
            continue
        x = history["btc_return"].to_numpy(dtype="float64")
        y = history["alt_return"].to_numpy(dtype="float64")
        design = np.column_stack([np.ones(len(x), dtype="float64"), x])
        alpha, beta = np.linalg.lstsq(design, y, rcond=None)[0]
        frame.loc[list(day_indexes), "alpha"] = float(alpha)
        frame.loc[list(day_indexes), "beta"] = float(beta)
    frame["residual"] = frame["alt_return"] - frame["alpha"] - frame["beta"] * frame["btc_return"]
    frame["residual_6h"] = frame["residual"].rolling(RESIDUAL_SUM_HOURS, min_periods=RESIDUAL_SUM_HOURS).sum()
    historical = frame["residual_6h"].shift(1)
    mean = historical.rolling(lookback_hours, min_periods=lookback_hours).mean()
    std = historical.rolling(lookback_hours, min_periods=lookback_hours).std(ddof=0)
    frame["z"] = (frame["residual_6h"] - mean) / std.replace(0.0, np.nan)
    return frame


def _funding_cashflow_fraction(
    frame: pd.DataFrame,
    funding: pd.DataFrame,
    *,
    entry_time: int,
    exit_time: int,
    entry_price: float,
    signed_initial_notional: float,
    close_column: str,
) -> float:
    if signed_initial_notional == 0.0 or funding.empty:
        return 0.0
    events = funding[(funding["timestamp"] > entry_time) & (funding["timestamp"] <= exit_time)]
    if events.empty:
        return 0.0
    position_sign = 1.0 if signed_initial_notional > 0 else -1.0
    initial_abs = abs(signed_initial_notional)
    cashflow = 0.0
    close_time = frame["close_time"].to_numpy(dtype="int64")
    close = frame[close_column].to_numpy(dtype="float64")
    for event in events.itertuples(index=False):
        idx = int(np.searchsorted(close_time, int(event.timestamp), side="right") - 1)
        mark_ratio = close[idx] / entry_price if idx >= 0 else 1.0
        cashflow += -position_sign * float(event.funding_rate) * initial_abs * mark_ratio
    return cashflow


def replay_pair(
    symbol: str,
    frame: pd.DataFrame,
    alt_funding: pd.DataFrame,
    btc_funding: pd.DataFrame,
) -> list[dict[str, Any]]:
    episodes: list[dict[str, Any]] = []
    index = 0
    while index < len(frame) - 2:
        row = frame.iloc[index]
        z = float(row["z"]) if pd.notna(row["z"]) else float("nan")
        beta = float(row["beta"]) if pd.notna(row["beta"]) else float("nan")
        if not math.isfinite(z) or not math.isfinite(beta) or beta <= 0.0 or abs(z) < ENTRY_Z:
            index += 1
            continue
        alt_side = -1.0 if z >= ENTRY_Z else 1.0
        btc_weight = -alt_side * beta
        entry_index = index + 1
        entry = frame.iloc[entry_index]
        exit_index: int | None = None
        exit_reason = "MAX_HOLD"
        for cursor in range(entry_index, min(len(frame) - 1, entry_index + MAX_HOLD_HOURS)):
            z_now = frame.iloc[cursor]["z"]
            crossed = pd.notna(z_now) and ((alt_side > 0 and float(z_now) >= 0.0) or (alt_side < 0 and float(z_now) <= 0.0))
            if crossed:
                exit_index = cursor + 1
                exit_reason = "RESIDUAL_ZERO_CROSS"
                break
        if exit_index is None:
            exit_index = entry_index + MAX_HOLD_HOURS
        if exit_index >= len(frame):
            break
        exit_row = frame.iloc[exit_index]
        alt_entry = float(entry["alt_open"])
        btc_entry = float(entry["btc_open"])
        alt_exit = float(exit_row["alt_open"])
        btc_exit = float(exit_row["btc_open"])
        gross_fraction = alt_side * (alt_exit / alt_entry - 1.0) + btc_weight * (btc_exit / btc_entry - 1.0)
        entry_time = int(entry["open_time"])
        exit_time = int(exit_row["open_time"])
        alt_cashflow = _funding_cashflow_fraction(
            frame,
            alt_funding,
            entry_time=entry_time,
            exit_time=exit_time,
            entry_price=alt_entry,
            signed_initial_notional=alt_side,
            close_column="alt_close",
        )
        btc_cashflow = _funding_cashflow_fraction(
            frame,
            btc_funding,
            entry_time=entry_time,
            exit_time=exit_time,
            entry_price=btc_entry,
            signed_initial_notional=btc_weight,
            close_column="btc_close",
        )
        funding_bps = (alt_cashflow + btc_cashflow) * 10_000.0
        gross_bps = gross_fraction * 10_000.0
        gross_exposure = 1.0 + abs(beta)
        base_cost = BASE_LEG_COST_BPS * gross_exposure
        stress_cost = STRESS_LEG_COST_BPS * gross_exposure
        fee_floor = FEE_FLOOR_LEG_BPS * gross_exposure
        episodes.append({
            "symbol": symbol,
            "side": "LONG_ALT_SHORT_BTC" if alt_side > 0 else "SHORT_ALT_LONG_BTC",
            "decision_time": int(row["close_time"]),
            "entry_time": entry_time,
            "exit_time": exit_time,
            "entry_z": z,
            "beta": beta,
            "gross_exposure_per_alt_notional": gross_exposure,
            "hold_hours": exit_index - entry_index,
            "exit_reason": exit_reason,
            "gross_bps": gross_bps,
            "funding_bps": funding_bps,
            "fee_floor_bps": fee_floor,
            "base_cost_bps": base_cost,
            "stress_cost_bps": stress_cost,
            "net_base_bps": gross_bps - base_cost + funding_bps,
            "net_stress_bps": gross_bps - stress_cost + funding_bps,
        })
        index = exit_index
    return episodes


def _block_bootstrap_lcb(episodes: pd.DataFrame) -> float | None:
    if episodes.empty:
        return None
    day = (episodes["entry_time"] // 86_400_000).astype("int64")
    daily = episodes.assign(day=day).groupby("day").agg(pnl=("net_base_bps", "sum"), count=("net_base_bps", "size"))
    calendar = np.arange(int(daily.index.min()), int(daily.index.max()) + 1, dtype="int64")
    daily = daily.reindex(calendar, fill_value=0.0)
    blocks = [daily.iloc[i : i + 7].to_numpy(dtype="float64") for i in range(0, len(daily), 7)]
    if len(blocks) < 8:
        return None
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    estimates = np.empty(BOOTSTRAP_RESAMPLES, dtype="float64")
    for sample_index in range(BOOTSTRAP_RESAMPLES):
        chosen = rng.integers(0, len(blocks), size=len(blocks))
        sample = np.concatenate([blocks[item] for item in chosen], axis=0)[: len(daily)]
        total_count = float(sample[:, 1].sum())
        estimates[sample_index] = float(sample[:, 0].sum() / total_count) if total_count else 0.0
    return float(np.quantile(estimates, 0.025))


def summarize(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    if not episodes:
        return {"episode_count": 0, "pass_development": False}
    frame = pd.DataFrame(episodes)
    per_symbol = frame.groupby("symbol").agg(
        episodes=("net_base_bps", "size"),
        net_base_expectancy_bps=("net_base_bps", "mean"),
        net_base_total_bps=("net_base_bps", "sum"),
    )
    sufficiently_sampled = per_symbol[per_symbol["episodes"] >= 20]
    positive_symbols = int((sufficiently_sampled["net_base_expectancy_bps"] > 0.0).sum())
    positive_total = float(per_symbol.loc[per_symbol["net_base_total_bps"] > 0.0, "net_base_total_bps"].sum())
    max_contribution = (
        float(per_symbol["net_base_total_bps"].max() / positive_total)
        if positive_total > 0.0
        else None
    )
    lcb = _block_bootstrap_lcb(frame)
    gross_mean = float(frame["gross_bps"].mean())
    fee_floor_mean = float(frame["fee_floor_bps"].mean())
    metrics: dict[str, Any] = {
        "episode_count": int(len(frame)),
        "symbols_with_20_events": int(len(sufficiently_sampled)),
        "positive_expectancy_symbols_with_20_events": positive_symbols,
        "gross_expectancy_bps": gross_mean,
        "mean_fee_floor_bps": fee_floor_mean,
        "net_base_expectancy_bps": float(frame["net_base_bps"].mean()),
        "net_stress_expectancy_bps": float(frame["net_stress_bps"].mean()),
        "net_base_lcb95_bps": lcb,
        "max_positive_symbol_contribution": max_contribution,
        "median_beta": float(frame["beta"].median()),
        "median_gross_exposure_per_alt_notional": float(frame["gross_exposure_per_alt_notional"].median()),
        "median_hold_hours": float(frame["hold_hours"].median()),
        "symbol_metrics": per_symbol.reset_index().to_dict(orient="records"),
    }
    metrics["gates"] = {
        "sample_total_200": len(frame) >= 200,
        "sample_6_symbols_20": len(sufficiently_sampled) >= 6,
        "gross_clears_fee_floor": gross_mean > fee_floor_mean,
        "net_base_positive": metrics["net_base_expectancy_bps"] > 0.0,
        "net_stress_positive": metrics["net_stress_expectancy_bps"] > 0.0,
        "bootstrap_lcb95_positive": lcb is not None and lcb > 0.0,
        "six_symbols_positive": positive_symbols >= 6,
        "concentration_lte_35pct": max_contribution is not None and max_contribution <= 0.35,
    }
    metrics["pass_development"] = all(metrics["gates"].values())
    return metrics


def build_report(
    bars: dict[str, pd.DataFrame],
    funding: dict[str, pd.DataFrame],
) -> dict[str, Any]:
    btc = bars[BTC_SYMBOL]
    episodes: list[dict[str, Any]] = []
    for symbol in DEFAULT_SYMBOLS:
        if symbol == BTC_SYMBOL:
            continue
        residual = build_causal_residual_frame(bars[symbol], btc)
        episodes.extend(replay_pair(symbol, residual, funding[symbol], funding[BTC_SYMBOL]))
    metrics = summarize(episodes)
    report: dict[str, Any] = {
        "schema_version": "factor_neutral_residual_prebuild_v1",
        "hypothesis_id": HYPOTHESIS_ID,
        "spec_sha256": SPEC_SHA256,
        "scope": {
            "start": START,
            "end_exclusive": DEVELOPMENT_END,
            "partition": "DEVELOPMENT_ONLY",
            "validation_read": False,
            "holdout_read": False,
            "symbols": list(DEFAULT_SYMBOLS),
        },
        "cost_model": {
            "contract": "CostModelV2",
            "evidence_quality": "ESTIMATED",
            "base_per_leg_roundtrip_bps": BASE_LEG_COST_BPS,
            "stress_per_leg_roundtrip_bps": STRESS_LEG_COST_BPS,
            "fee_floor_per_leg_roundtrip_bps": FEE_FLOOR_LEG_BPS,
            "signed_funding": "point_in_time_per_leg",
        },
        "bootstrap": {
            "method": "whole_7_calendar_day_blocks_common_across_symbols",
            "resamples": BOOTSTRAP_RESAMPLES,
            "seed": BOOTSTRAP_SEED,
        },
        "metrics": metrics,
        "episodes": episodes,
        "verdict": "PASS_DEVELOPMENT" if metrics.get("pass_development") else "FALSIFIED_LOCAL_RELATIVE_VALUE",
        "runtime_authority": "NONE",
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":")).encode()
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="One-shot Development-only factor-neutral residual prebuild")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    bars: dict[str, pd.DataFrame] = {}
    funding: dict[str, pd.DataFrame] = {}
    for symbol in DEFAULT_SYMBOLS:
        bars[symbol] = load_monthly_1h(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
        funding[symbol] = load_monthly_funding(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
    report = build_report(bars, funding)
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

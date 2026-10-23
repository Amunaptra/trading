from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


FIVE_MINUTES_MS = 5 * 60 * 1000
FIFTEEN_MINUTES_MS = 15 * 60 * 1000
HOUR_MS = 60 * 60 * 1000
DAY_MS = 24 * HOUR_MS
RETURN_CONTRACT = "LINEAR_USDT_M_FIXED_QUANTITY_ENTRY_NOTIONAL_V1"


def linear_notional_return_pct(entry: float, exit_price: float, side: str) -> float:
    """Price PnL / entry notional for a fixed-quantity linear contract.

    This is not leveraged margin ROI, inverse-contract return, or net PnL.
    Entry/exit values remain the caller's declared model price assumptions.
    """
    if side not in ("long", "short"):
        raise ValueError("linear_return_side_invalid")
    if any(isinstance(value, bool) for value in (entry, exit_price)):
        raise ValueError("linear_return_price_invalid")
    entry, exit_price = float(entry), float(exit_price)
    if not all(math.isfinite(value) and value > 0 for value in (entry, exit_price)):
        raise ValueError("linear_return_price_invalid")
    sign = 1.0 if side == "long" else -1.0
    return sign * (exit_price - entry) / entry * 100.0


@dataclass(frozen=True)
class ReplayConfig:
    compression_bars: int = 12
    max_compression_width_atr: float = 3.0
    atr_period: int = 14
    volume_period: int = 24
    min_breakout_body_atr: float = 0.60
    min_breakout_volume_ratio: float = 1.25
    min_close_location: float = 0.70
    max_breakout_extension_atr: float = 1.50
    retest_window_5m_bars: int = 12
    retest_touch_tolerance_atr: float = 0.15
    retest_failure_tolerance_atr: float = 0.35
    stop_buffer_atr: float = 0.10
    min_risk_pct: float = 0.20
    max_risk_pct: float = 2.50
    outcome_bars_5m: int = 96
    adverse_entry_pct: float = 0.13
    round_trip_cost_pct: float = 0.26
    independence_ms: int = DAY_MS


SPLITS = {
    "train": ("2026-05-20T00:00:00Z", "2026-06-20T00:00:00Z"),
    "validation": ("2026-06-24T00:00:00Z", "2026-07-08T00:00:00Z"),
    "audit": ("2026-07-12T00:00:00Z", "2026-07-25T00:00:00Z"),
}


def _ms(value: str) -> int:
    return int(pd.Timestamp(value).timestamp() * 1000)


def _read_symbol_timeframe(
    root: Path,
    symbol: str,
    timeframe: str,
    start_ms: int,
    end_ms: int,
) -> pd.DataFrame:
    base = root / f"symbol={symbol}" / f"timeframe={timeframe}"
    paths = sorted(base.glob("year=*/month=*/data.parquet"))
    if not paths:
        return pd.DataFrame()
    columns = [
        "open_time",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "close_time",
        "quote_volume",
    ]
    frames = [pd.read_parquet(path, columns=columns) for path in paths]
    frame = pd.concat(frames, ignore_index=True)
    frame = frame.drop_duplicates("open_time", keep="last").sort_values("open_time")
    frame = frame[
        (frame["open_time"] >= start_ms)
        & (frame["open_time"] < end_ms)
        & (frame["close_time"] < end_ms)
    ].copy()
    if frame.empty:
        return frame
    expected = {"5m": FIVE_MINUTES_MS, "15m": FIFTEEN_MINUTES_MS, "1h": HOUR_MS}[timeframe]
    frame["gap_before"] = frame["open_time"].diff().fillna(expected) != expected
    return frame.reset_index(drop=True)


def _true_range(frame: pd.DataFrame) -> pd.Series:
    previous_close = frame["close"].shift(1)
    return pd.concat(
        [
            frame["high"] - frame["low"],
            (frame["high"] - previous_close).abs(),
            (frame["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)


def _prepare_15m(frame: pd.DataFrame, config: ReplayConfig) -> pd.DataFrame:
    result = frame.copy()
    result["atr"] = _true_range(result).rolling(config.atr_period).mean()
    result["volume_mean"] = result["quote_volume"].shift(1).rolling(config.volume_period).mean()
    result["range_high"] = result["high"].shift(1).rolling(config.compression_bars).max()
    result["range_low"] = result["low"].shift(1).rolling(config.compression_bars).min()
    result["range_width_atr"] = (result["range_high"] - result["range_low"]) / result["atr"]
    recent_gap = result["gap_before"].rolling(config.compression_bars + 1).max().fillna(True)
    result["history_contiguous"] = ~recent_gap.astype(bool)
    return result


def _prepare_1h(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame[["close_time", "close", "gap_before"]].copy()
    result["ema20"] = result["close"].ewm(span=20, adjust=False, min_periods=50).mean()
    result["ema50"] = result["close"].ewm(span=50, adjust=False, min_periods=50).mean()
    result["ema20_prior"] = result["ema20"].shift(3)
    result["trend_side"] = np.where(
        (result["ema20"] > result["ema50"]) & (result["ema20"] > result["ema20_prior"]),
        "long",
        np.where(
            (result["ema20"] < result["ema50"]) & (result["ema20"] < result["ema20_prior"]),
            "short",
            None,
        ),
    )
    return result.dropna(subset=["trend_side"])


def _close_location(row: Any, side: str) -> float:
    width = float(row.high) - float(row.low)
    if width <= 0:
        return 0.0
    if side == "long":
        return (float(row.close) - float(row.low)) / width
    return (float(row.high) - float(row.close)) / width


def _outcome(
    bars: pd.DataFrame,
    entry_index: int,
    side: str,
    entry: float,
    stop: float,
    target_r: float,
    config: ReplayConfig,
) -> dict[str, Any] | None:
    path = bars.iloc[entry_index : entry_index + config.outcome_bars_5m]
    if len(path) != config.outcome_bars_5m or bool(path["gap_before"].iloc[1:].any()):
        return None
    risk = abs(entry - stop)
    target = entry + target_r * risk if side == "long" else entry - target_r * risk
    mfe_r = 0.0
    mae_r = 0.0
    exit_price = float(path.iloc[-1].close)
    exit_reason = "horizon"
    exit_time = int(path.iloc[-1].close_time)
    for row in path.itertuples():
        favorable = (float(row.high) - entry) if side == "long" else (entry - float(row.low))
        adverse = (float(row.low) - entry) if side == "long" else (entry - float(row.high))
        mfe_r = max(mfe_r, favorable / risk)
        mae_r = min(mae_r, adverse / risk)
        stop_hit = float(row.low) <= stop if side == "long" else float(row.high) >= stop
        target_hit = float(row.high) >= target if side == "long" else float(row.low) <= target
        if stop_hit:
            exit_price = stop
            exit_reason = "stop"
            exit_time = int(row.close_time)
            break
        if target_hit:
            exit_price = target
            exit_reason = "target"
            exit_time = int(row.close_time)
            break
    gross_pct = linear_notional_return_pct(entry, exit_price, side)
    return {
        "target_r": target_r,
        "exit_reason": exit_reason,
        "exit_time": exit_time,
        "exit_ref_price": exit_price,
        "return_contract": RETURN_CONTRACT,
        "gross_pct": gross_pct,
        "net_pct": gross_pct - config.round_trip_cost_pct,
        "mfe_r": mfe_r,
        "mae_r": mae_r,
    }


def evaluate_symbol(
    root: Path,
    symbol: str,
    start_ms: int,
    end_ms: int,
    config: ReplayConfig,
) -> list[dict[str, Any]]:
    bars_15m = _read_symbol_timeframe(root, symbol, "15m", start_ms - 15 * DAY_MS, end_ms)
    bars_5m = _read_symbol_timeframe(root, symbol, "5m", start_ms - DAY_MS, end_ms + DAY_MS)
    bars_1h = _read_symbol_timeframe(root, symbol, "1h", start_ms - 90 * DAY_MS, end_ms)
    if bars_15m.empty or bars_5m.empty or bars_1h.empty:
        return []
    bars_15m = _prepare_15m(bars_15m, config)
    trends = _prepare_1h(bars_1h)
    if trends.empty:
        return []
    trend_times = trends["close_time"].to_numpy()
    five_open_times = bars_5m["open_time"].to_numpy()
    events: list[dict[str, Any]] = []
    last_entry_time = -10**30
    for row in bars_15m.itertuples():
        decision_time = int(row.close_time)
        if decision_time < start_ms or decision_time >= end_ms:
            continue
        if not bool(row.history_contiguous) or not math.isfinite(float(row.atr)) or float(row.atr) <= 0:
            continue
        if float(row.range_width_atr) > config.max_compression_width_atr:
            continue
        side = None
        level = None
        if float(row.close) > float(row.range_high) and float(row.close) > float(row.open):
            side, level = "long", float(row.range_high)
        elif float(row.close) < float(row.range_low) and float(row.close) < float(row.open):
            side, level = "short", float(row.range_low)
        if side is None or level is None:
            continue
        body_atr = abs(float(row.close) - float(row.open)) / float(row.atr)
        volume_ratio = float(row.quote_volume) / float(row.volume_mean) if float(row.volume_mean) > 0 else 0.0
        extension_atr = abs(float(row.close) - level) / float(row.atr)
        if body_atr < config.min_breakout_body_atr:
            continue
        if volume_ratio < config.min_breakout_volume_ratio:
            continue
        if _close_location(row, side) < config.min_close_location:
            continue
        if extension_atr > config.max_breakout_extension_atr:
            continue
        trend_index = int(np.searchsorted(trend_times, decision_time, side="right") - 1)
        if trend_index < 0 or str(trends.iloc[trend_index].trend_side) != side:
            continue
        first_5m = int(np.searchsorted(five_open_times, decision_time + 1, side="left"))
        reclaim_index = None
        reclaim_row = None
        for index in range(first_5m, min(first_5m + config.retest_window_5m_bars, len(bars_5m))):
            candidate = bars_5m.iloc[index]
            if bool(candidate.gap_before):
                break
            if side == "long":
                touched = float(candidate.low) <= level + config.retest_touch_tolerance_atr * float(row.atr)
                held = float(candidate.low) >= level - config.retest_failure_tolerance_atr * float(row.atr)
                reclaimed = float(candidate.close) > level and float(candidate.close) > float(candidate.open)
            else:
                touched = float(candidate.high) >= level - config.retest_touch_tolerance_atr * float(row.atr)
                held = float(candidate.high) <= level + config.retest_failure_tolerance_atr * float(row.atr)
                reclaimed = float(candidate.close) < level and float(candidate.close) < float(candidate.open)
            if touched and held and reclaimed:
                reclaim_index, reclaim_row = index, candidate
                break
        if reclaim_index is None or reclaim_row is None or reclaim_index + 1 >= len(bars_5m):
            continue
        entry_index = reclaim_index + 1
        entry_bar = bars_5m.iloc[entry_index]
        entry_time = int(entry_bar.open_time)
        if entry_time - last_entry_time < config.independence_ms:
            continue
        raw_entry = float(entry_bar.open)
        adverse = config.adverse_entry_pct / 100.0
        entry = raw_entry * (1.0 + adverse) if side == "long" else raw_entry * (1.0 - adverse)
        if side == "long":
            stop = min(float(reclaim_row.low), level - config.retest_failure_tolerance_atr * float(row.atr)) - config.stop_buffer_atr * float(row.atr)
        else:
            stop = max(float(reclaim_row.high), level + config.retest_failure_tolerance_atr * float(row.atr)) + config.stop_buffer_atr * float(row.atr)
        risk_pct = abs(entry - stop) / entry * 100.0
        if risk_pct < config.min_risk_pct or risk_pct > config.max_risk_pct:
            continue
        outcomes = {}
        valid = True
        for target_r in (1.0, 1.5, 2.0):
            result = _outcome(bars_5m, entry_index, side, entry, stop, target_r, config)
            if result is None:
                valid = False
                break
            outcomes[str(target_r)] = result
        if not valid:
            continue
        last_entry_time = entry_time
        events.append(
            {
                "symbol": symbol,
                "side": side,
                "decision_time": decision_time,
                "entry_time": entry_time,
                "level": level,
                "entry": entry,
                "stop": stop,
                "risk_pct": risk_pct,
                "compression_width_atr": float(row.range_width_atr),
                "body_atr": body_atr,
                "volume_ratio": volume_ratio,
                "extension_atr": extension_atr,
                "outcomes": outcomes,
            }
        )
    return events


def _metrics(events: list[dict[str, Any]], target_r: str) -> dict[str, Any]:
    values = [float(row["outcomes"][target_r]["net_pct"]) for row in events]
    gross = [float(row["outcomes"][target_r]["gross_pct"]) for row in events]
    wins = [value for value in values if value > 0]
    losses = [value for value in values if value < 0]
    return {
        "n": len(values),
        "symbols": len({row["symbol"] for row in events}),
        "independent_days": len({int(row["entry_time"]) // DAY_MS for row in events}),
        "wins": len(wins),
        "losses": len(losses),
        "gross_expectancy_pct": float(np.mean(gross)) if gross else None,
        "net_expectancy_pct": float(np.mean(values)) if values else None,
        "net_total_pct": float(np.sum(values)) if values else None,
        "profit_factor": float(sum(wins) / abs(sum(losses))) if losses else None,
        "median_mfe_r": float(np.median([row["outcomes"][target_r]["mfe_r"] for row in events])) if events else None,
        "median_mae_r": float(np.median([row["outcomes"][target_r]["mae_r"] for row in events])) if events else None,
        "exit_reasons": pd.Series([row["outcomes"][target_r]["exit_reason"] for row in events]).value_counts().to_dict() if events else {},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("data_lake/parquet/binance_um/klines"))
    parser.add_argument("--universe", type=Path, default=Path("ws_collector/runtime/last_good_universe.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("immutable_research_output_already_exists")
    universe_payload = json.loads(args.universe.read_text(encoding="utf-8"))
    symbols = sorted(set(universe_payload.get("selected_symbols") or universe_payload.get("engine_symbols") or []))
    config = ReplayConfig()
    all_events: dict[str, list[dict[str, Any]]] = {}
    for split, (start, end) in SPLITS.items():
        events: list[dict[str, Any]] = []
        for symbol in symbols:
            events.extend(evaluate_symbol(args.root, symbol, _ms(start), _ms(end), config))
        events.sort(key=lambda row: (row["entry_time"], row["symbol"]))
        all_events[split] = events
    report = {
        "schema_version": "compression_reclaim_v1_exploratory_replay_linear_v1_1",
        "return_contract": RETURN_CONTRACT,
        "supersedes_return_arithmetic_only": "compression_reclaim_v1_exploratory_replay",
        "stamp": "NOT_PROMOTION_ELIGIBLE",
        "survivorship_bias": "current_last_good_universe_membership",
        "config": config.__dict__,
        "splits": {
            split: {
                "window": SPLITS[split],
                "metrics": {target: _metrics(events, target) for target in ("1.0", "1.5", "2.0")},
                "events": events,
            }
            for split, events in all_events.items()
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({split: payload["metrics"] for split, payload in report["splits"].items()}, indent=2))


if __name__ == "__main__":
    main()

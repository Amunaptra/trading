from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import asdict, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

from strategy_layer.breakout_price_action_v1 import (
    FAILURE_VERSION,
    CONTINUATION_VERSION,
    BreakoutAcceptanceContinuationEngineV1,
    BreakoutConfig,
    BreakoutFailureRangeReversalEngineV1,
    find_breakout,
    structure_bias,
)


MINUTE_MS = 60_000
FIVE_MINUTES_MS = 5 * MINUTE_MS
FIFTEEN_MINUTES_MS = 15 * MINUTE_MS
HOUR_MS = 60 * MINUTE_MS
FOUR_HOURS_MS = 4 * HOUR_MS
DAY_MS = 24 * HOUR_MS
STAMP = "NOT_PROMOTION_ELIGIBLE"
SCHEMA_VERSION = "current_breakout_exact_replay_v1"


def canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def iso_ms(value: str) -> int:
    return int(pd.Timestamp(value).timestamp() * 1000)


def utc_iso(value_ms: int) -> str:
    return datetime.fromtimestamp(value_ms / 1000, tz=timezone.utc).isoformat()


def read_json_with_hash(path: Path) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes()
    payload = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected object: {path}")
    return payload, hashlib.sha256(raw).hexdigest()


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def parquet_paths(root: Path, symbol: str, timeframe: str) -> list[Path]:
    return sorted(
        (root / f"symbol={symbol}" / f"timeframe={timeframe}").glob(
            "year=*/month=*/data.parquet"
        )
    )


def load_bars(
    root: Path,
    symbol: str,
    timeframe: str,
    start_ms: int,
    end_exclusive_ms: int,
) -> pd.DataFrame:
    columns = [
        "open_time",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "close_time",
    ]
    frames = []
    for path in parquet_paths(root, symbol, timeframe):
        frame = pd.read_parquet(path, columns=columns)
        if not frame.empty:
            frames.append(frame)
    if not frames:
        return pd.DataFrame(columns=columns)
    frame = pd.concat(frames, ignore_index=True)
    for column in ("open", "high", "low", "close", "volume"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    for column in ("open_time", "close_time"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=columns).copy()
    frame["open_time"] = frame["open_time"].astype("int64")
    frame["close_time"] = frame["close_time"].astype("int64")
    frame = frame[
        (frame["open_time"] >= start_ms)
        & (frame["open_time"] < end_exclusive_ms)
        & (frame["close_time"] < end_exclusive_ms)
    ]
    return (
        frame.sort_values(["open_time", "close_time"])
        .drop_duplicates("open_time", keep="last")
        .reset_index(drop=True)
    )


def funding_paths(root: Path, symbol: str) -> list[Path]:
    return sorted(
        (root / f"symbol={symbol}").glob("year=*/month=*/data.parquet")
    )


def load_funding(
    root: Path,
    symbol: str,
    start_ms: int,
    end_exclusive_ms: int,
) -> pd.DataFrame:
    frames = []
    for path in funding_paths(root, symbol):
        available = set(pd.read_parquet(path).columns)
        columns = [column for column in ("timestamp", "funding_rate") if column in available]
        if len(columns) != 2:
            continue
        frames.append(pd.read_parquet(path, columns=columns))
    if not frames:
        return pd.DataFrame(columns=["timestamp", "funding_rate"])
    frame = pd.concat(frames, ignore_index=True)
    frame["timestamp"] = pd.to_numeric(frame["timestamp"], errors="coerce")
    frame["funding_rate"] = pd.to_numeric(frame["funding_rate"], errors="coerce")
    frame = frame.dropna().copy()
    frame["timestamp"] = frame["timestamp"].astype("int64")
    return (
        frame[
            (frame["timestamp"] >= start_ms)
            & (frame["timestamp"] < end_exclusive_ms)
        ]
        .sort_values("timestamp")
        .drop_duplicates("timestamp", keep="last")
        .reset_index(drop=True)
    )


def expected_step(timeframe: str) -> int:
    return {
        "5m": FIVE_MINUTES_MS,
        "15m": FIFTEEN_MINUTES_MS,
        "1h": HOUR_MS,
        "4h": FOUR_HOURS_MS,
    }[timeframe]


def recent_rows(frame: pd.DataFrame, as_of_ms: int, limit: int = 220) -> list[dict[str, Any]]:
    if frame.empty:
        return []
    close_times = frame["close_time"].to_numpy(dtype="int64")
    end = int(np.searchsorted(close_times, as_of_ms, side="right"))
    start = max(0, end - limit)
    rows = frame.iloc[start:end].to_dict("records")
    for row in rows:
        row["closed"] = True
    return rows


def first_rows_after(
    frame: pd.DataFrame,
    event_close_ms: int,
    count: int,
) -> pd.DataFrame:
    if frame.empty:
        return frame
    opens = frame["open_time"].to_numpy(dtype="int64")
    start = int(np.searchsorted(opens, event_close_ms + 1, side="left"))
    return frame.iloc[start : start + count]


def true_range_atr(frame: pd.DataFrame, period: int = 14) -> pd.Series:
    previous_close = frame["close"].shift(1)
    true_range = pd.concat(
        [
            frame["high"] - frame["low"],
            (frame["high"] - previous_close).abs(),
            (frame["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return true_range.rolling(period, min_periods=period).mean()


def breakout_config(
    registry: dict[str, Any],
    version: str,
) -> BreakoutConfig:
    row = next(
        item
        for item in registry.get("engines") or []
        if item.get("strategy_version") == version
    )
    raw = dict(row.get("config") or {})
    allowed = {field.name for field in fields(BreakoutConfig)}
    raw = {key: value for key, value in raw.items() if key in allowed}
    raw["execution_enabled"] = bool(row.get("execution_enabled"))
    raw["exit_policy_id"] = str(registry.get("exit_policy_id") or "profit_lock_trail_v1")
    raw["exit_policy_version"] = str(registry.get("exit_policy_version") or "1")
    raw["exit_policy"] = dict(registry.get("exit_policy") or {})
    return BreakoutConfig(**raw)


def find_breakout_events(
    one_hour: pd.DataFrame,
    config: BreakoutConfig,
    start_ms: int,
    end_ms: int,
) -> list[dict[str, Any]]:
    rows = one_hour.to_dict("records")
    events = []
    for index, row in enumerate(rows):
        close_time = int(row["close_time"])
        if close_time < start_ms - 3 * HOUR_MS or close_time >= end_ms:
            continue
        window = rows[max(0, index - 219) : index + 1]
        breakout = find_breakout(window, config)
        if breakout and int(breakout["close_time"]) == close_time:
            events.append(breakout)
    return events


def evaluate_event(
    engine: Any,
    symbol: str,
    bars: dict[str, pd.DataFrame],
    decision_time_ms: int,
) -> dict[str, Any]:
    raw = {
        timeframe: recent_rows(frame, decision_time_ms)
        for timeframe, frame in bars.items()
    }
    now = datetime.fromtimestamp((decision_time_ms + 1) / 1000, tz=timezone.utc)
    return engine.evaluate(symbol, raw, now).to_dict()


def generate_symbol_plans(
    symbol: str,
    bars: dict[str, pd.DataFrame],
    continuation: BreakoutAcceptanceContinuationEngineV1,
    failure: BreakoutFailureRangeReversalEngineV1,
    start_ms: int,
    end_ms: int,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    events = find_breakout_events(bars["1h"], continuation.config, start_ms, end_ms)
    plans: dict[str, dict[str, Any]] = {}
    counters: dict[str, int] = {
        "breakout_events": len(events),
        "continuation_evaluations": 0,
        "failure_evaluations": 0,
    }
    for event in events:
        confirmations = first_rows_after(bars["15m"], int(event["close_time"]), 2)
        if len(confirmations) < 2:
            counters["confirmation_path_incomplete"] = counters.get("confirmation_path_incomplete", 0) + 1
            continue
        continuation_time = int(confirmations.iloc[1]["close_time"])
        counters["continuation_evaluations"] += 1
        observation = evaluate_event(
            continuation,
            symbol,
            bars,
            continuation_time,
        )
        state_key = f"continuation_state:{observation.get('state')}"
        counters[state_key] = counters.get(state_key, 0) + 1
        if isinstance(observation.get("plan"), dict):
            plan = dict(observation["plan"])
            plan["replay_observation_id"] = observation.get("observation_id")
            plans[str(plan["plan_id"])] = plan

        for _, confirmation in confirmations.iterrows():
            decision_time = int(confirmation["close_time"])
            counters["failure_evaluations"] += 1
            observation = evaluate_event(
                failure,
                symbol,
                bars,
                decision_time,
            )
            state_key = f"failure_state:{observation.get('state')}"
            counters[state_key] = counters.get(state_key, 0) + 1
            if isinstance(observation.get("plan"), dict):
                plan = dict(observation["plan"])
                plan["replay_observation_id"] = observation.get("observation_id")
                plans[str(plan["plan_id"])] = plan
                break
    return list(plans.values()), counters


def rebase_geometry(plan: dict[str, Any], adverse_pct: float) -> tuple[float, float]:
    reference_entry = float(plan["entry"])
    reference_stop = float(plan["stop"])
    side = str(plan["side"])
    risk_ratio = abs(reference_entry - reference_stop) / reference_entry
    adverse = adverse_pct / 100.0
    entry = (
        reference_entry * (1.0 + adverse)
        if side == "long"
        else reference_entry * (1.0 - adverse)
    )
    stop = entry * (1.0 - risk_ratio) if side == "long" else entry * (1.0 + risk_ratio)
    return entry, stop


def funding_return(
    funding: pd.DataFrame,
    side: str,
    start_ms: int,
    end_ms: int,
) -> tuple[float, int]:
    if funding.empty or end_ms <= start_ms:
        return 0.0, 0
    rows = funding[
        (funding["timestamp"] > start_ms)
        & (funding["timestamp"] <= end_ms)
    ]
    signed = float(rows["funding_rate"].sum()) if not rows.empty else 0.0
    return (-signed if side == "long" else signed) * 100.0, len(rows)


def economic_floor_stop(
    side: str,
    entry: float,
    notional: float,
    config: dict[str, Any],
) -> float | None:
    if not config.get("enabled") or min(entry, notional) <= 0:
        return None
    quantity = notional / entry
    fee = float(config.get("taker_fee_rate_per_side") or 0.0005)
    exit_adverse = float(config.get("exit_adverse_rate") or 0.0008)
    reserve = float(config.get("funding_buffer_usdt") or 0.10) + float(
        config.get("min_net_lock_usdt") or 0.25
    )
    if side == "long":
        required_fill = (entry * quantity * (1.0 + fee) + reserve) / (
            quantity * (1.0 - fee)
        )
        return required_fill / (1.0 - exit_adverse)
    required_fill = (entry * quantity * (1.0 - fee) - reserve) / (
        quantity * (1.0 + fee)
    )
    return required_fill / (1.0 + exit_adverse) if required_fill > 0 else None


def risk_normalized_notional(entry: float, stop: float, settings: dict[str, Any]) -> float:
    source = settings.get("strategy_v4_source") or {}
    dynamic = source.get("dynamic_margin") or {}
    risk_cfg = (settings.get("risk") or {}).get("risk_normalized_sizing") or {}
    margin = float(dynamic.get("min_margin_usdt") or 20.0)
    leverage = float(dynamic.get("max_leverage") or (settings.get("risk") or {}).get("max_leverage") or 10)
    target_risk = float(risk_cfg.get("target_risk_usdt") or 1.5)
    min_notional = float(risk_cfg.get("min_notional_usdt") or 20.0)
    global_max = float(risk_cfg.get("max_notional_usdt") or 500.0)
    natural_max = margin * leverage
    risk_ratio = abs(entry - stop) / entry
    if risk_ratio <= 0:
        return min_notional
    return max(min_notional, min(global_max, natural_max, target_risk / risk_ratio))


def atr_asof(one_hour: pd.DataFrame, as_of_ms: int) -> float:
    if one_hour.empty:
        return 0.0
    close_times = one_hour["close_time"].to_numpy(dtype="int64")
    index = int(np.searchsorted(close_times, as_of_ms, side="right") - 1)
    if index < 0 or "atr14" not in one_hour:
        return 0.0
    value = float(one_hour.iloc[index]["atr14"])
    return value if math.isfinite(value) and value > 0 else 0.0


def side_pnl(side: str, entry: float, price: float) -> float:
    return price - entry if side == "long" else entry - price


def stop_hit(side: str, stop: float, high: float, low: float) -> bool:
    return low <= stop if side == "long" else high >= stop


def simulate_exit(
    plan: dict[str, Any],
    bars_5m: pd.DataFrame,
    bars_1h: pd.DataFrame,
    funding: pd.DataFrame,
    settings: dict[str, Any],
    adverse_pct: float,
    outcome_end_ms: int,
) -> dict[str, Any]:
    side = str(plan["side"])
    entry, initial_stop = rebase_geometry(plan, adverse_pct)
    risk = abs(entry - initial_stop)
    if side not in {"long", "short"} or min(entry, initial_stop, risk) <= 0:
        return {"status": "excluded", "reason": "invalid_rebased_geometry"}
    notional = risk_normalized_notional(entry, initial_stop, settings)
    policy = dict(plan.get("exit_policy") or {})
    trail_cfg = ((settings.get("profit_lock_mirror") or {}).get("strategy_trail") or {})
    economic_cfg = trail_cfg.get("economic_floor") or {}
    economic_stop = economic_floor_stop(side, entry, notional, economic_cfg)
    opens = bars_5m["open_time"].to_numpy(dtype="int64")
    start = int(np.searchsorted(opens, int(plan["event_time_ms"]) + 1, side="left"))
    path = bars_5m.iloc[start:]
    path = path[path["close_time"] <= outcome_end_ms]
    if path.empty:
        return {"status": "excluded", "reason": "outcome_path_missing"}
    expected_first_open = int(plan["event_time_ms"]) + 1
    actual_first_open = int(path.iloc[0]["open_time"])
    if actual_first_open != expected_first_open:
        return {
            "status": "excluded",
            "reason": "outcome_path_gap_at_entry",
            "expected_first_open": expected_first_open,
            "actual_first_open": actual_first_open,
        }

    current_stop = initial_stop
    peak = entry
    mfe_r = 0.0
    mae_r = 0.0
    updates = 0
    last_close_time = int(plan["event_time_ms"])
    previous_open = None
    exit_price = None
    exit_time = None
    exit_reason = None
    activation_time = None
    for row in path.itertuples():
        if previous_open is not None and int(row.open_time) - previous_open != FIVE_MINUTES_MS:
            return {
                "status": "excluded",
                "reason": "outcome_path_gap",
                "gap_after": last_close_time,
            }
        previous_open = int(row.open_time)
        high = float(row.high)
        low = float(row.low)
        close = float(row.close)
        favorable = side_pnl(side, entry, high if side == "long" else low) / risk
        adverse = side_pnl(side, entry, low if side == "long" else high) / risk
        mfe_r = max(mfe_r, favorable)
        mae_r = min(mae_r, adverse)

        # The stop active before this bar wins same-bar ambiguity. A trail
        # derived from this bar can only protect subsequent bars.
        if stop_hit(side, current_stop, high, low):
            exit_price = current_stop
            exit_time = int(row.close_time)
            exit_reason = "initial_stop" if updates == 0 else "strategy_trail_stop"
            break

        peak = max(peak, high) if side == "long" else min(peak, low)
        peak_r = side_pnl(side, entry, peak) / risk
        activation_r = float(policy.get("activation_r") or 1.0)
        if peak_r >= activation_r:
            activation_time = activation_time or int(row.close_time)
            atr_cfg = policy.get("atr") or {}
            atr = atr_asof(bars_1h, int(row.close_time))
            if atr > 0:
                floor_r = 0.0
                for tier in policy.get("floor_tiers") or []:
                    if peak_r >= float(tier.get("min_mfe_r") or 0.0):
                        floor_r = max(floor_r, float(tier.get("protected_r") or 0.0))
                atr_price = (
                    peak - float(atr_cfg.get("mult") or 1.65) * atr
                    if side == "long"
                    else peak + float(atr_cfg.get("mult") or 1.65) * atr
                )
                atr_r = side_pnl(side, entry, atr_price) / risk
                give_cfg = policy.get("mfe_giveback") or {}
                giveback_r = (
                    peak_r * float(give_cfg.get("lock_ratio") or 0.70)
                    if peak_r >= float(give_cfg.get("starts_at_r") or 4.0)
                    else 0.0
                )
                current_r = side_pnl(side, entry, current_stop) / risk
                economic_r = (
                    side_pnl(side, entry, economic_stop) / risk
                    if economic_stop is not None
                    and (
                        (side == "long" and entry < economic_stop < close)
                        or (side == "short" and close < economic_stop < entry)
                    )
                    else 0.0
                )
                candidate_r = max(current_r, floor_r, atr_r, giveback_r, economic_r)
                candidate = entry + risk * candidate_r if side == "long" else entry - risk * candidate_r
                min_step = risk * float(policy.get("min_stop_step_r") or 0.10)
                improves = (
                    candidate > current_stop + min_step and candidate < close
                    if side == "long"
                    else candidate < current_stop - min_step and candidate > close
                )
                if improves:
                    current_stop = candidate
                    updates += 1
        last_close_time = int(row.close_time)

    if exit_price is None:
        return {
            "status": "open_at_outcome_end",
            "entry_time": int(plan["event_time_ms"]),
            "last_close_time": last_close_time,
            "side": side,
            "entry": entry,
            "initial_stop": initial_stop,
            "current_stop": current_stop,
            "notional_usdt": notional,
            "mfe_r": mfe_r,
            "mae_r": mae_r,
            "trail_updates": updates,
        }

    gross_pct = side_pnl(side, entry, exit_price) / entry * 100.0
    cost_pct = float(plan.get("estimated_cost_pct") or 0.26)
    funding_pct, funding_event_count = funding_return(
        funding,
        side,
        int(plan["event_time_ms"]),
        int(exit_time),
    )
    net_pct = gross_pct - cost_pct + funding_pct
    realized_r = side_pnl(side, entry, exit_price) / risk
    return {
        "status": "closed",
        "entry_time": int(plan["event_time_ms"]),
        "exit_time": int(exit_time),
        "holding_hours": (int(exit_time) - int(plan["event_time_ms"])) / HOUR_MS,
        "exit_reason": exit_reason,
        "side": side,
        "entry": entry,
        "initial_stop": initial_stop,
        "exit_price": exit_price,
        "notional_usdt": notional,
        "gross_pct": gross_pct,
        "cost_pct": cost_pct,
        "funding_pct": funding_pct,
        "funding_event_count": funding_event_count,
        "net_pct": net_pct,
        "gross_usdt": gross_pct / 100.0 * notional,
        "net_usdt": net_pct / 100.0 * notional,
        "realized_r": realized_r,
        "mfe_r": mfe_r,
        "mae_r": mae_r,
        "giveback_r": mfe_r - realized_r,
        "trail_updates": updates,
        "activation_time": activation_time,
    }


def btc_context(
    btc_4h: pd.DataFrame,
    as_of_ms: int,
    config: BreakoutConfig,
) -> str:
    rows = recent_rows(btc_4h, as_of_ms)
    side, _evidence = structure_bias(rows, config)
    return side or "neutral"


def bootstrap_ci_by_day(values: list[tuple[int, float]], seed: int = 1701) -> dict[str, Any]:
    if not values:
        return {"low_95": None, "high_95": None, "cluster_count": 0}
    by_day: dict[int, list[float]] = {}
    for timestamp, value in values:
        by_day.setdefault(timestamp // DAY_MS, []).append(value)
    days = sorted(by_day)
    if len(days) < 2:
        mean = float(np.mean([value for _, value in values]))
        return {"low_95": mean, "high_95": mean, "cluster_count": len(days)}
    rng = np.random.default_rng(seed)
    samples = []
    for _ in range(5000):
        selected = rng.choice(days, size=len(days), replace=True)
        sample = [value for day in selected for value in by_day[int(day)]]
        samples.append(float(np.mean(sample)))
    return {
        "low_95": float(np.quantile(samples, 0.025)),
        "high_95": float(np.quantile(samples, 0.975)),
        "cluster_count": len(days),
    }


def metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [row for row in rows if row.get("status") == "closed"]
    net = [float(row["net_usdt"]) for row in closed]
    gross = [float(row["gross_usdt"]) for row in closed]
    wins = [value for value in net if value > 0]
    losses = [value for value in net if value < 0]
    return {
        "generated_plans": len(rows),
        "closed": len(closed),
        "open_at_outcome_end": sum(row.get("status") == "open_at_outcome_end" for row in rows),
        "excluded": sum(row.get("status") == "excluded" for row in rows),
        "wins": len(wins),
        "losses": len(losses),
        "gross_usdt": float(sum(gross)),
        "net_usdt": float(sum(net)),
        "expectancy_usdt": float(np.mean(net)) if net else None,
        "profit_factor": float(sum(wins) / abs(sum(losses))) if losses else None,
        "median_mfe_r": float(np.median([row["mfe_r"] for row in closed])) if closed else None,
        "median_mae_r": float(np.median([row["mae_r"] for row in closed])) if closed else None,
        "median_giveback_r": float(np.median([row["giveback_r"] for row in closed])) if closed else None,
        "median_holding_hours": float(np.median([row["holding_hours"] for row in closed])) if closed else None,
        "mfe_ge_1r": sum(float(row["mfe_r"]) >= 1.0 for row in closed),
        "mfe_ge_2r": sum(float(row["mfe_r"]) >= 2.0 for row in closed),
        "exit_reasons": pd.Series([row["exit_reason"] for row in closed]).value_counts().to_dict() if closed else {},
        "bootstrap_utc_day_95ci_expectancy_usdt": bootstrap_ci_by_day(
            [(int(row["entry_time"]), float(row["net_usdt"])) for row in closed]
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--entry-start", default="2026-05-04T00:00:00Z")
    parser.add_argument("--entry-end", default="2026-07-25T00:00:00Z")
    parser.add_argument("--outcome-end", default="2026-08-02T12:00:00Z")
    parser.add_argument("--registry", type=Path, default=Path("strategy_layer/config/strategy_registry_v1.json"))
    parser.add_argument("--settings", type=Path, default=Path("execution_layer_v4/config/settings.json"))
    parser.add_argument("--universe", type=Path, default=Path("ws_collector/runtime/last_good_universe.json"))
    parser.add_argument("--kline-root", type=Path, default=Path("data_lake/parquet/binance_um/klines"))
    parser.add_argument("--funding-root", type=Path, default=Path("data_lake/parquet/binance_um/funding"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--events-output", type=Path, required=True)
    args = parser.parse_args()

    entry_start = iso_ms(args.entry_start)
    entry_end = iso_ms(args.entry_end)
    outcome_end = iso_ms(args.outcome_end)
    if not entry_start < entry_end < outcome_end:
        raise ValueError("expected entry_start < entry_end < outcome_end")
    registry, registry_sha256 = read_json_with_hash(args.registry)
    settings, settings_sha256 = read_json_with_hash(args.settings)
    universe, universe_sha256 = read_json_with_hash(args.universe)
    symbols = sorted(set(universe.get("selected_symbols") or []))
    if not symbols:
        raise RuntimeError("empty current universe")

    continuation_config = breakout_config(registry, CONTINUATION_VERSION)
    failure_config = breakout_config(registry, FAILURE_VERSION)
    continuation = BreakoutAcceptanceContinuationEngineV1(continuation_config)
    failure = BreakoutFailureRangeReversalEngineV1(failure_config)
    history_starts = {
        "5m": entry_start - 2 * DAY_MS,
        "15m": entry_start - 7 * DAY_MS,
        "1h": entry_start - 30 * DAY_MS,
        "4h": entry_start - 45 * DAY_MS,
    }
    btc_4h = load_bars(args.kline_root, "BTCUSDT", "4h", history_starts["4h"], outcome_end)

    all_plans: list[dict[str, Any]] = []
    counters: dict[str, int] = {}
    symbol_data: dict[str, tuple[dict[str, pd.DataFrame], pd.DataFrame]] = {}
    for symbol in symbols:
        bars = {
            timeframe: load_bars(
                args.kline_root,
                symbol,
                timeframe,
                history_starts[timeframe],
                outcome_end,
            )
            for timeframe in ("5m", "15m", "1h", "4h")
        }
        if any(frame.empty for frame in bars.values()):
            counters["symbol_input_missing"] = counters.get("symbol_input_missing", 0) + 1
            continue
        bars["1h"]["atr14"] = true_range_atr(bars["1h"], 14)
        funding = load_funding(args.funding_root, symbol, entry_start, outcome_end)
        symbol_data[symbol] = (bars, funding)
        plans, symbol_counters = generate_symbol_plans(
            symbol,
            bars,
            continuation,
            failure,
            entry_start,
            entry_end,
        )
        for key, value in symbol_counters.items():
            counters[key] = counters.get(key, 0) + int(value)
        for plan in plans:
            plan["btc_context"] = btc_context(
                btc_4h,
                int(plan["event_time_ms"]),
                continuation_config,
            )
            all_plans.append(plan)

    unique_plans = {
        str(plan["plan_id"]): plan
        for plan in all_plans
        if entry_start <= int(plan["event_time_ms"]) < entry_end
    }
    ordered_plans = sorted(
        unique_plans.values(),
        key=lambda row: (int(row["event_time_ms"]), str(row["symbol"]), str(row["strategy_version"])),
    )
    scenarios = {
        "reference_fill": 0.0,
        "bounded_adverse_0_15pct": 0.15,
    }
    event_rows = []
    for plan in ordered_plans:
        bars, funding = symbol_data[str(plan["symbol"])]
        for scenario, adverse_pct in scenarios.items():
            result = simulate_exit(
                plan,
                bars["5m"],
                bars["1h"],
                funding,
                settings,
                adverse_pct,
                outcome_end,
            )
            event_rows.append(
                {
                    "schema_version": "current_breakout_exact_replay_event_v1",
                    "stamp": STAMP,
                    "scenario": scenario,
                    "plan_id": plan["plan_id"],
                    "strategy_version": plan["strategy_version"],
                    "symbol": plan["symbol"],
                    "btc_context": plan.get("btc_context"),
                    **result,
                }
            )

    grouped: dict[str, Any] = {}
    for scenario in scenarios:
        scenario_rows = [row for row in event_rows if row["scenario"] == scenario]
        grouped[scenario] = {
            "overall": metrics(scenario_rows),
            "by_engine": {
                version: metrics([row for row in scenario_rows if row["strategy_version"] == version])
                for version in (CONTINUATION_VERSION, FAILURE_VERSION)
            },
            "by_btc_context": {
                context: metrics([row for row in scenario_rows if row.get("btc_context") == context])
                for context in ("long", "short", "neutral")
            },
        }

    plans_by_timestamp = pd.Series(
        [int(plan["event_time_ms"]) for plan in ordered_plans]
    ).value_counts()
    reference_closed = sorted(
        [
            row
            for row in event_rows
            if row["scenario"] == "reference_fill" and row.get("status") == "closed"
        ],
        key=lambda row: (int(row["entry_time"]), str(row["symbol"])),
    )
    active_symbol_until: dict[str, int] = {}
    same_symbol_overlap_plans = 0
    for row in reference_closed:
        symbol = str(row["symbol"])
        if active_symbol_until.get(symbol, -1) >= int(row["entry_time"]):
            same_symbol_overlap_plans += 1
        active_symbol_until[symbol] = max(
            active_symbol_until.get(symbol, -1), int(row["exit_time"])
        )

    entry_days = (entry_end - entry_start) / DAY_MS
    report = {
        "schema_version": SCHEMA_VERSION,
        "stamp": STAMP,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "windows": {
            "entry_start": args.entry_start,
            "entry_end_exclusive": args.entry_end,
            "outcome_end": args.outcome_end,
            "entry_days": entry_days,
        },
        "lineage": {
            "registry_path": str(args.registry),
            "registry_sha256": registry_sha256,
            "settings_path": str(args.settings),
            "settings_sha256": settings_sha256,
            "universe_path": str(args.universe),
            "universe_sha256": universe_sha256,
            "engine_source": "strategy_layer.breakout_price_action_v1 imported directly",
        },
        "contract": {
            "continuation_config": asdict(continuation_config),
            "failure_config": asdict(failure_config),
            "signal_source": "production-public data lake",
            "execution_model": "public reference and live V4 bounded IOC 0.15pct adverse scenarios",
            "exit_model": "implemented stop plus closed-5m pessimistic strategy ATR/MFE trail",
            "same_bar_rule": "stop_active_before_bar_wins; trail update applies next bar",
            "cost_model": "plan estimated_cost_pct plus point-in-time funding",
            "time_stop": "not applied because current V4 implementation does not consume registry time_stop",
            "historical_spread_basis": "unavailable; generated plans are an execution upper bound",
            "universe_membership": "current last_good_universe survivorship-biased cohort",
        },
        "capacity": {
            "universe_symbols": len(symbols),
            "loaded_symbols": len(symbol_data),
            "unique_plans": len(ordered_plans),
            "plans_per_entry_day": len(ordered_plans) / entry_days,
            "unique_plan_days": len({int(plan["event_time_ms"]) // DAY_MS for plan in ordered_plans}),
            "unique_plan_symbols": len({str(plan["symbol"]) for plan in ordered_plans}),
            "engine_plan_counts": pd.Series([plan["strategy_version"] for plan in ordered_plans]).value_counts().to_dict() if ordered_plans else {},
            "generation_counters": counters,
            "portfolio_capacity_diagnostics": {
                "constraints_applied": False,
                "distinct_entry_timestamps": int(len(plans_by_timestamp)),
                "max_plans_same_timestamp": int(plans_by_timestamp.max()) if not plans_by_timestamp.empty else 0,
                "timestamps_above_10_slots": int((plans_by_timestamp > 10).sum()),
                "plans_at_timestamps_above_10_slots": int(plans_by_timestamp[plans_by_timestamp > 10].sum()),
                "same_symbol_overlap_plans_reference_fill": same_symbol_overlap_plans,
            },
        },
        "results": grouped,
        "limitations": [
            "No historical point-in-time Collector universe ledger exists; current membership creates survivorship bias.",
            "Historical bid/ask, depth and Demo/public basis are unavailable; spread and basis submit guards cannot be replayed.",
            "Five-minute OHLC cannot reproduce two-minute mark-path ordering; trail changes are delayed until bar close and apply to the next bar.",
            "Open outcomes at outcome_end are not forced closed and are excluded from closed-trade expectancy.",
            "Plans are evaluated independently; V4 ten-slot and one-position-per-symbol portfolio arbitration is not applied.",
            "This report is offline evidence and cannot authorize V4, Shadow or capital changes.",
        ],
    }
    report["report_payload_sha256"] = canonical_sha256(report)
    atomic_write(args.output, json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    lines = "".join(json.dumps(row, ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n" for row in event_rows)
    atomic_write(args.events_output, lines)
    print(json.dumps({"capacity": report["capacity"], "results": grouped}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

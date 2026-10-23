from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .acquire_official_funding import DEFAULT_SYMBOLS, _atomic_write
from .development_replay import DEVELOPMENT_END, FEE, PRICE_ADVERSE, START, STRESS_MULTIPLIER, add_fixed_core_liquidity, summarize
from .feature_engine import build_causal_features
from .historical_dataset import load_monthly_1h, load_monthly_funding
from .market_context_v0 import classify_market_context
from .models import canonical_sha256
from .portfolio_replay import _close_position, _portfolio_gate, build_pair_correlations
from .range_reversion_v0 import HYPOTHESIS_ID, PRIMARY_TRIAL_ID, RangeTrial, trials


LEDGER_PAYLOAD_SHA256 = "TO_BE_SEALED"


def _context(frame: pd.DataFrame, symbol: str) -> pd.DataFrame:
    rows = [classify_market_context(symbol, row).to_dict() for _, row in frame.iterrows()]
    out = frame.copy()
    out["context.valid"] = [row["valid"] for row in rows]
    out["context.trendiness"] = [row["trendiness_state"] for row in rows]
    out["context.volatility"] = [row["volatility_state"] for row in rows]
    return out


def _candidate_from_setup(
    symbol: str,
    frame: pd.DataFrame,
    index: int,
    setup: dict[str, Any],
    trial: RangeTrial,
) -> dict[str, Any] | None:
    row = frame.iloc[index]
    previous = frame.iloc[index - 1]
    rsi = float(row["indicator.rsi.14"])
    previous_rsi = float(previous["indicator.rsi.14"])
    distance = float(row["trend.distance_ema_atr.1h.48"])
    previous_distance = float(previous["trend.distance_ema_atr.1h.48"])
    side = str(setup["side"])
    crossed = previous_rsi <= trial.rsi_extreme < rsi if side == "LONG" else previous_rsi >= 100.0 - trial.rsi_extreme > rsi
    contracts = abs(distance) < abs(previous_distance)
    if not crossed or not contracts:
        return None
    atr = float(row["vol.atr.1h.14"])
    if side == "LONG":
        boundary = float(row["structure.support.1h.168"])
        if float(row["close"]) <= boundary:
            return None
        stop = boundary - trial.boundary_buffer_atr * atr
    else:
        boundary = float(row["structure.resistance.1h.168"])
        if float(row["close"]) >= boundary:
            return None
        stop = boundary + trial.boundary_buffer_atr * atr
    risk_price = float(row["close"]) - stop if side == "LONG" else stop - float(row["close"])
    risk_bps = risk_price / float(row["close"]) * 10_000.0
    if not math.isfinite(risk_bps) or risk_bps <= 0 or 26.0 / risk_bps > 0.15:
        return None
    return {
        "symbol": symbol,
        "side": side,
        "score": abs(distance),
        "decision_time": int(row["close_time"]),
        "stop": stop,
        "requested_risk_fraction": 0.0025,
        "liquidity": float(row["liquidity.median_daily_quote_30d"]),
    }


def replay_trial(
    frames: dict[str, pd.DataFrame],
    funding: dict[str, pd.DataFrame],
    correlations: dict[tuple[str, str], np.ndarray],
    trial: RangeTrial,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    reference = frames[next(iter(frames))]["open_time"].to_numpy(dtype="int64")
    positions: dict[str, dict[str, Any]] = {}
    setups: dict[str, dict[str, Any] | None] = {symbol: None for symbol in frames}
    cooldown_until = {symbol: 0 for symbol in frames}
    pending: list[dict[str, Any]] = []
    episodes: list[dict[str, Any]] = []
    counters: Counter[str] = Counter()
    funding_arrays = {symbol: (data["timestamp"].to_numpy(dtype="int64"), data["funding_rate"].to_numpy(dtype="float64")) for symbol, data in funding.items()}

    for index in range(1, len(reference)):
        previous_index = index - 1
        open_time = int(reference[index])
        for symbol in list(positions):
            position = positions[symbol]
            if position.get("pending_exit_reason"):
                episode = _close_position(position, float(frames[symbol].iloc[index]["open"]), open_time, str(position["pending_exit_reason"]), frames[symbol], *funding_arrays[symbol])
                episodes.append(episode)
                cooldown_until[symbol] = open_time + 4 * 3_600_000
                del positions[symbol]

        for candidate in sorted(pending, key=lambda item: (-float(item["score"]), -float(item["liquidity"]), str(item["symbol"]))):
            symbol = str(candidate["symbol"])
            if symbol in positions:
                counters["SYMBOL_NOT_FLAT"] += 1
                continue
            gate = _portfolio_gate(candidate, positions, correlations, previous_index)
            if gate:
                counters[gate] += 1
                continue
            entry_ref = float(frames[symbol].iloc[index]["open"])
            stop = float(candidate["stop"])
            risk_price = entry_ref - stop if candidate["side"] == "LONG" else stop - entry_ref
            risk_bps = risk_price / entry_ref * 10_000.0
            if risk_price <= 0 or 26.0 / risk_bps > 0.15:
                counters["ENTRY_INVALID_AFTER_GAP"] += 1
                continue
            positions[symbol] = {
                **candidate,
                "trial_id": trial.trial_id,
                "entry_time": open_time,
                "entry_ref": entry_ref,
                "risk_price": risk_price,
                "risk_bps": risk_bps,
                "mfe_r": 0.0,
                "mae_r": 0.0,
                "bars_held": 0,
                "pending_exit_reason": None,
            }
            counters["ENTRIES"] += 1
        pending = []

        stopped: list[str] = []
        for symbol, position in positions.items():
            row = frames[symbol].iloc[index]
            entry = float(position["entry_ref"])
            risk = float(position["risk_price"])
            position["bars_held"] += 1
            if position["side"] == "LONG":
                position["mfe_r"] = max(float(position["mfe_r"]), (float(row["high"]) - entry) / risk)
                position["mae_r"] = min(float(position["mae_r"]), (float(row["low"]) - entry) / risk)
                hit = float(row["low"]) <= float(position["stop"])
                exit_ref = min(float(row["open"]), float(position["stop"]))
            else:
                position["mfe_r"] = max(float(position["mfe_r"]), (entry - float(row["low"])) / risk)
                position["mae_r"] = min(float(position["mae_r"]), (entry - float(row["high"])) / risk)
                hit = float(row["high"]) >= float(position["stop"])
                exit_ref = max(float(row["open"]), float(position["stop"]))
            if hit:
                episodes.append(_close_position(position, exit_ref, int(row["close_time"]), "PROTECTIVE_STOP", frames[symbol], *funding_arrays[symbol]))
                cooldown_until[symbol] = int(row["close_time"]) + 12 * 3_600_000
                stopped.append(symbol)
        for symbol in stopped:
            del positions[symbol]

        for symbol, position in positions.items():
            row = frames[symbol].iloc[index]
            center = float(row["close"]) >= float(row["trend.ema.1h.48"]) if position["side"] == "LONG" else float(row["close"]) <= float(row["trend.ema.1h.48"])
            context_break = row["context.trendiness"] == "TRENDING" or row["context.volatility"] == "SHOCK"
            max_hold = int(position["bars_held"]) >= 48
            if center or context_break or max_hold:
                position["pending_exit_reason"] = "CENTER_REACHED" if center else "CONTEXT_BREAK" if context_break else "MAX_HOLD"

        if index + 1 >= len(reference):
            continue
        decision_time = int(frames[next(iter(frames))].iloc[index]["close_time"])
        for symbol, frame in frames.items():
            if symbol in positions or decision_time < cooldown_until[symbol]:
                setups[symbol] = None
                continue
            row = frame.iloc[index]
            context_ok = bool(row["context.valid"]) and row["context.trendiness"] == "RANGING" and row["context.volatility"] == "NORMAL" and not bool(row["shock.state"])
            if not context_ok or not bool(row["liquidity.eligible"]):
                setups[symbol] = None
                continue
            setup = setups[symbol]
            if setup is not None and index > int(setup["expires_index"]):
                counters["SETUP_EXPIRED"] += 1
                setup = None
                setups[symbol] = None
            if setup is not None:
                candidate = _candidate_from_setup(symbol, frame, index, setup, trial)
                if candidate:
                    pending.append(candidate)
                    counters["TRIGGERS"] += 1
                    setups[symbol] = None
                    continue
            distance = float(row["trend.distance_ema_atr.1h.48"])
            rsi = float(row["indicator.rsi.14"])
            close = float(row["close"])
            support = float(row["structure.support.1h.168"])
            resistance = float(row["structure.resistance.1h.168"])
            if distance <= -trial.distance_atr and rsi <= trial.rsi_extreme and close > support:
                setups[symbol] = {"side": "LONG", "expires_index": index + 12}
                counters["WATCHING_LONG"] += 1
            elif distance >= trial.distance_atr and rsi >= 100.0 - trial.rsi_extreme and close < resistance:
                setups[symbol] = {"side": "SHORT", "expires_index": index + 12}
                counters["WATCHING_SHORT"] += 1
    return episodes, dict(sorted(counters.items()))


def summarize_range(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    metrics = summarize(episodes)
    if not episodes:
        return metrics
    frame = pd.DataFrame(episodes).sort_values("exit_time")
    equity = (frame["net_base_r"] * frame["requested_risk_fraction"]).cumsum()
    stress = (frame["net_stress_r"] * frame["requested_risk_fraction"]).cumsum()
    metrics.update({
        "portfolio_net_base_return_fraction_uncompounded": float(equity.iloc[-1]),
        "portfolio_net_stress_return_fraction_uncompounded": float(stress.iloc[-1]),
        "center_exit_rate": float((frame["exit_reason"] == "CENTER_REACHED").mean()),
        "context_break_exit_rate": float((frame["exit_reason"] == "CONTEXT_BREAK").mean()),
    })
    return metrics


def classify_development_status(reports: list[dict[str, Any]]) -> str:
    if max((int(item["metrics"].get("episode_count", 0)) for item in reports), default=0) < 400:
        return "RETIRED_DEVELOPMENT_CAPACITY_GATE_FAIL"
    any_positive = any(
        item["metrics"].get("net_base_expectancy_bps", -1.0) > 0
        and item["metrics"].get("net_stress_expectancy_bps", -1.0) >= 0
        for item in reports
    )
    return "DEVELOPMENT_REQUIRES_FULL_GATE_EVALUATION" if any_positive else "RETIRED_DEVELOPMENT_ECONOMIC_GATE_FAIL"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_text())
    if ledger["hypothesis_id"] != HYPOTHESIS_ID or len(ledger["trials"]) != 8:
        raise ValueError("range ledger mismatch")
    frames: dict[str, pd.DataFrame] = {}
    funding: dict[str, pd.DataFrame] = {}
    for symbol in DEFAULT_SYMBOLS:
        bars = load_monthly_1h(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
        frames[symbol] = _context(build_causal_features(bars, "1h"), symbol)
        funding[symbol] = load_monthly_funding(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
    add_fixed_core_liquidity(frames)
    correlations = build_pair_correlations(frames)
    reports = []
    all_episodes: list[dict[str, Any]] = []
    for trial in trials():
        episodes, counters = replay_trial(frames, funding, correlations, trial)
        all_episodes.extend(episodes)
        reports.append({"trial": asdict(trial), "metrics": summarize_range(episodes), "state_counters": counters})
    result: dict[str, Any] = {
        "schema_version": "RangeReversionV0DevelopmentReplayV1",
        "status": classify_development_status(reports),
        "hypothesis_id": HYPOTHESIS_ID,
        "ledger_payload_sha256": ledger["ledger_payload_sha256"],
        "dataset_seal_payload_sha256": ledger["dataset_seal_payload_sha256"],
        "primary_trial_id": PRIMARY_TRIAL_ID,
        "scope": {"start": START, "end_exclusive": DEVELOPMENT_END, "symbols": list(DEFAULT_SYMBOLS)},
        "limitations": ["fixed core-10 not survivorship-free", "walk-forward/bootstrap gates not yet evaluated", "validation and holdout not read"],
        "trials": reports,
        "episodes": all_episodes,
    }
    result["report_payload_sha256"] = canonical_sha256(result)
    _atomic_write(args.output, json.dumps(result, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({"output": str(args.output), "status": result["status"], "report_payload_sha256": result["report_payload_sha256"], "trial_metrics": [{"trial_id": item["trial"]["trial_id"], **item["metrics"], "state_counters": item["state_counters"]} for item in reports]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

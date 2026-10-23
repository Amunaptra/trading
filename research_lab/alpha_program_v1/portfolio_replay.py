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
from .development_replay import (
    DEVELOPMENT_END,
    FEE,
    PRICE_ADVERSE,
    START,
    STRESS_MULTIPLIER,
    Trial,
    _episode_pnl,
    add_fixed_core_liquidity,
    add_trial_score,
    summarize,
    trials,
)
from .feature_engine import align_completed_4h, build_causal_features
from .historical_dataset import derive_closed_4h, load_monthly_1h, load_monthly_funding
from .models import canonical_sha256


MAX_POSITIONS = 8
MAX_AGGREGATE_RISK = 0.015
MAX_DIRECTION_RISK = 0.010
MAX_CLUSTER_POSITIONS = 2
MAX_CLUSTER_RISK = 0.005
CORRELATION_HOURS = 720
CORRELATION_THRESHOLD = 0.80


def _context_multiplier(side: str, score_4h: float) -> float:
    signed = score_4h if side == "LONG" else -score_4h
    if signed >= 0.25:
        return 1.0
    if signed <= -0.25:
        return 0.5
    return 0.75


def build_pair_correlations(frames: dict[str, pd.DataFrame]) -> dict[tuple[str, str], np.ndarray]:
    closes = pd.DataFrame({symbol: frame["close"].to_numpy() for symbol, frame in frames.items()})
    returns = closes.pct_change(fill_method=None)
    result: dict[tuple[str, str], np.ndarray] = {}
    symbols = list(frames)
    for left_index, left in enumerate(symbols):
        for right in symbols[left_index + 1 :]:
            result[(left, right)] = (
                returns[left]
                .rolling(CORRELATION_HOURS, min_periods=CORRELATION_HOURS)
                .corr(returns[right])
                .to_numpy(dtype="float64")
            )
    return result


def _correlation(
    pair_correlations: dict[tuple[str, str], np.ndarray], left: str, right: str, index: int
) -> float:
    if left == right:
        return 1.0
    key = (left, right) if (left, right) in pair_correlations else (right, left)
    value = pair_correlations[key][index]
    return float(value) if math.isfinite(value) else 0.0


def _candidate_component(
    candidate_symbol: str,
    active_symbols: list[str],
    pair_correlations: dict[tuple[str, str], np.ndarray],
    index: int,
) -> set[str]:
    nodes = set(active_symbols) | {candidate_symbol}
    component = {candidate_symbol}
    frontier = [candidate_symbol]
    while frontier:
        current = frontier.pop()
        for other in nodes - component:
            if abs(_correlation(pair_correlations, current, other, index)) >= CORRELATION_THRESHOLD:
                component.add(other)
                frontier.append(other)
    return component


def _portfolio_gate(
    candidate: dict[str, Any],
    positions: dict[str, dict[str, Any]],
    pair_correlations: dict[tuple[str, str], np.ndarray],
    decision_index: int,
) -> str | None:
    if len(positions) >= MAX_POSITIONS:
        return "MAX_POSITIONS"
    requested = float(candidate["requested_risk_fraction"])
    if sum(float(position["requested_risk_fraction"]) for position in positions.values()) + requested > MAX_AGGREGATE_RISK + 1e-12:
        return "MAX_AGGREGATE_RISK"
    same_direction = sum(
        float(position["requested_risk_fraction"])
        for position in positions.values()
        if position["side"] == candidate["side"]
    )
    if same_direction + requested > MAX_DIRECTION_RISK + 1e-12:
        return "MAX_DIRECTION_RISK"
    component = _candidate_component(candidate["symbol"], list(positions), pair_correlations, decision_index)
    component_positions = [positions[symbol] for symbol in component if symbol in positions]
    if len(component_positions) + 1 > MAX_CLUSTER_POSITIONS:
        return "MAX_CORRELATION_CLUSTER_POSITIONS"
    if sum(float(position["requested_risk_fraction"]) for position in component_positions) + requested > MAX_CLUSTER_RISK + 1e-12:
        return "MAX_CORRELATION_CLUSTER_RISK"
    return None


def _funding_fraction(
    position: dict[str, Any],
    exit_time: int,
    frame: pd.DataFrame,
    funding_ts: np.ndarray,
    funding_rates: np.ndarray,
) -> float:
    left = int(np.searchsorted(funding_ts, int(position["entry_time"]), side="right"))
    right = int(np.searchsorted(funding_ts, exit_time, side="right"))
    close_times = frame["close_time"].to_numpy(dtype="int64")
    closes = frame["close"].to_numpy(dtype="float64")
    sign = 1.0 if position["side"] == "LONG" else -1.0
    result = 0.0
    for timestamp, rate in zip(funding_ts[left:right], funding_rates[left:right]):
        mark_index = int(np.searchsorted(close_times, int(timestamp), side="right")) - 1
        mark = float(closes[mark_index]) if mark_index >= 0 else float(position["entry_ref"])
        result += -sign * float(rate) * mark / float(position["entry_ref"])
    return result


def _close_position(
    position: dict[str, Any],
    exit_ref: float,
    exit_time: int,
    exit_reason: str,
    frame: pd.DataFrame,
    funding_ts: np.ndarray,
    funding_rates: np.ndarray,
) -> dict[str, Any]:
    entry_ref = float(position["entry_ref"])
    risk_bps = float(position["risk_bps"])
    side = str(position["side"])
    funding_fraction = _funding_fraction(position, exit_time, frame, funding_ts, funding_rates)
    gross_bps = ((exit_ref - entry_ref) / entry_ref if side == "LONG" else (entry_ref - exit_ref) / entry_ref) * 10_000.0
    net_base = _episode_pnl(side, entry_ref, exit_ref, funding_fraction, stress=False)
    net_stress = _episode_pnl(side, entry_ref, exit_ref, funding_fraction, stress=True)
    return {
        "trial_id": position["trial_id"],
        "symbol": position["symbol"],
        "side": side,
        "decision_time": position["decision_time"],
        "entry_time": position["entry_time"],
        "exit_time": exit_time,
        "exit_reason": exit_reason,
        "entry_ref": entry_ref,
        "exit_ref": exit_ref,
        "risk_bps": risk_bps,
        "requested_risk_fraction": position["requested_risk_fraction"],
        "gross_bps": gross_bps,
        "net_base_bps": net_base,
        "net_stress_bps": net_stress,
        "net_base_r": net_base / risk_bps,
        "net_stress_r": net_stress / risk_bps,
        "portfolio_net_base_fraction": (net_base / risk_bps) * float(position["requested_risk_fraction"]),
        "portfolio_net_stress_fraction": (net_stress / risk_bps) * float(position["requested_risk_fraction"]),
        "funding_bps": funding_fraction * 10_000.0,
        "mfe_r": position["mfe_r"],
        "mae_r": position["mae_r"],
        "hold_hours": position["bars_held"],
    }


def replay_portfolio(
    frames: dict[str, pd.DataFrame],
    funding: dict[str, pd.DataFrame],
    pair_correlations: dict[tuple[str, str], np.ndarray],
    trial: Trial,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    scored = {symbol: add_trial_score(frame, trial).reset_index(drop=True) for symbol, frame in frames.items()}
    reference_times = scored[next(iter(scored))]["open_time"].to_numpy(dtype="int64")
    if any(not np.array_equal(frame["open_time"].to_numpy(dtype="int64"), reference_times) for frame in scored.values()):
        raise ValueError("symbol time grids differ")
    funding_arrays = {
        symbol: (
            values["timestamp"].to_numpy(dtype="int64"),
            values["funding_rate"].to_numpy(dtype="float64"),
        )
        for symbol, values in funding.items()
    }
    positions: dict[str, dict[str, Any]] = {}
    cooldown_until = {symbol: 0 for symbol in scored}
    pending_candidates: list[dict[str, Any]] = []
    episodes: list[dict[str, Any]] = []
    rejects: Counter[str] = Counter()

    for index in range(1, len(reference_times)):
        previous_index = index - 1
        open_time = int(reference_times[index])

        for symbol in list(positions):
            position = positions[symbol]
            if position.get("pending_exit_reason"):
                row = scored[symbol].iloc[index]
                episode = _close_position(
                    position,
                    float(row["open"]),
                    open_time,
                    str(position["pending_exit_reason"]),
                    scored[symbol],
                    *funding_arrays[symbol],
                )
                episodes.append(episode)
                cooldown_until[symbol] = open_time + 3_600_000
                del positions[symbol]

        for candidate in sorted(
            pending_candidates,
            key=lambda item: (-abs(float(item["score"])), -float(item["liquidity"]), str(item["symbol"])),
        ):
            symbol = str(candidate["symbol"])
            if symbol in positions:
                rejects["SYMBOL_NOT_FLAT"] += 1
                continue
            gate = _portfolio_gate(candidate, positions, pair_correlations, previous_index)
            if gate:
                rejects[gate] += 1
                continue
            row = scored[symbol].iloc[index]
            entry_ref = float(row["open"])
            risk_price = float(candidate["risk_price"])
            risk_bps = risk_price / entry_ref * 10_000.0
            side = str(candidate["side"])
            positions[symbol] = {
                **candidate,
                "trial_id": trial.trial_id,
                "entry_time": open_time,
                "entry_ref": entry_ref,
                "risk_bps": risk_bps,
                "stop": entry_ref - risk_price if side == "LONG" else entry_ref + risk_price,
                "best": entry_ref,
                "mfe_r": 0.0,
                "mae_r": 0.0,
                "bars_held": 0,
                "pending_exit_reason": None,
            }
        pending_candidates = []

        stopped: list[str] = []
        for symbol, position in positions.items():
            row = scored[symbol].iloc[index]
            entry_ref = float(position["entry_ref"])
            risk_price = float(position["risk_price"])
            position["bars_held"] += 1
            if position["side"] == "LONG":
                position["mfe_r"] = max(float(position["mfe_r"]), (float(row["high"]) - entry_ref) / risk_price)
                position["mae_r"] = min(float(position["mae_r"]), (float(row["low"]) - entry_ref) / risk_price)
                if float(row["low"]) <= float(position["stop"]):
                    exit_ref = min(float(row["open"]), float(position["stop"]))
                    stopped.append(symbol)
                else:
                    position["best"] = max(float(position["best"]), float(row["high"]))
                    proposed = float(position["best"]) - trial.atr_multiple * float(row["vol.atr.14"])
                    if math.isfinite(proposed):
                        position["stop"] = max(float(position["stop"]), proposed)
                    continue
            else:
                position["mfe_r"] = max(float(position["mfe_r"]), (entry_ref - float(row["low"])) / risk_price)
                position["mae_r"] = min(float(position["mae_r"]), (entry_ref - float(row["high"])) / risk_price)
                if float(row["high"]) >= float(position["stop"]):
                    exit_ref = max(float(row["open"]), float(position["stop"]))
                    stopped.append(symbol)
                else:
                    position["best"] = min(float(position["best"]), float(row["low"]))
                    proposed = float(position["best"]) + trial.atr_multiple * float(row["vol.atr.14"])
                    if math.isfinite(proposed):
                        position["stop"] = min(float(position["stop"]), proposed)
                    continue
            episode = _close_position(
                position,
                exit_ref,
                int(row["close_time"]),
                "PROTECTIVE_STOP",
                scored[symbol],
                *funding_arrays[symbol],
            )
            episodes.append(episode)
            cooldown_until[symbol] = int(row["close_time"]) + 6 * 3_600_000
        for symbol in stopped:
            del positions[symbol]

        decision_time = int(scored[next(iter(scored))].iloc[index]["close_time"])
        for symbol, position in positions.items():
            row = scored[symbol].iloc[index]
            score_now = float(row["trial.score"]) if not pd.isna(row["trial.score"]) else float("nan")
            zero_cross = (position["side"] == "LONG" and score_now < 0) or (position["side"] == "SHORT" and score_now > 0)
            if zero_cross or int(position["bars_held"]) >= 336:
                position["pending_exit_reason"] = "ZERO_CROSS" if zero_cross else "MAX_HOLD"

        if index + 1 >= len(reference_times):
            continue
        for symbol, frame in scored.items():
            if symbol in positions or decision_time < cooldown_until[symbol]:
                continue
            row = frame.iloc[index]
            score = row["trial.score"]
            if (
                pd.isna(score)
                or not bool(row["core.valid"])
                or not bool(row["4h.core.valid"])
                or bool(row["shock.state"])
                or not bool(row["liquidity.eligible"])
            ):
                continue
            if float(score) >= trial.threshold:
                side = "LONG"
            elif float(score) <= -trial.threshold:
                side = "SHORT"
            else:
                continue
            atr = float(row["vol.atr.14"])
            risk_price = trial.atr_multiple * atr
            decision_risk_bps = risk_price / float(row["close"]) * 10_000.0
            if not math.isfinite(decision_risk_bps) or decision_risk_bps <= 0 or 26.0 / decision_risk_bps > 0.15:
                rejects["COST_GATE"] += 1
                continue
            score_4h = float(row["4h.trend.score"])
            multiplier = _context_multiplier(side, score_4h)
            pending_candidates.append(
                {
                    "symbol": symbol,
                    "side": side,
                    "score": float(score),
                    "decision_time": decision_time,
                    "risk_price": risk_price,
                    "requested_risk_fraction": 0.0025 * multiplier,
                    "liquidity": float(row["liquidity.median_daily_quote_30d"]),
                }
            )

    return episodes, dict(sorted(rejects.items()))


def summarize_portfolio(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    result = summarize(episodes)
    if not episodes:
        return result
    frame = pd.DataFrame(episodes).sort_values("exit_time")
    equity = frame["portfolio_net_base_fraction"].cumsum()
    stress_equity = frame["portfolio_net_stress_fraction"].cumsum()
    drawdown = equity - equity.cummax()
    stress_drawdown = stress_equity - stress_equity.cummax()
    result.update(
        {
            "portfolio_net_base_return_fraction_uncompounded": float(equity.iloc[-1]),
            "portfolio_net_stress_return_fraction_uncompounded": float(stress_equity.iloc[-1]),
            "portfolio_max_drawdown_fraction_uncompounded": abs(float(drawdown.min())),
            "portfolio_stress_max_drawdown_fraction_uncompounded": abs(float(stress_drawdown.min())),
        }
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    frames: dict[str, pd.DataFrame] = {}
    funding: dict[str, pd.DataFrame] = {}
    for symbol in DEFAULT_SYMBOLS:
        one = load_monthly_1h(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
        one_features = build_causal_features(one, "1h")
        four_features = build_causal_features(derive_closed_4h(one), "4h")
        frames[symbol] = align_completed_4h(one_features, four_features)
        funding[symbol] = load_monthly_funding(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
    add_fixed_core_liquidity(frames)
    pair_correlations = build_pair_correlations(frames)
    reports: list[dict[str, Any]] = []
    all_episodes: list[dict[str, Any]] = []
    for trial in trials():
        episodes, rejects = replay_portfolio(frames, funding, pair_correlations, trial)
        all_episodes.extend(episodes)
        reports.append({"trial": asdict(trial), "metrics": summarize_portfolio(episodes), "allocator_rejections": rejects})
    result: dict[str, Any] = {
        "schema_version": "TrendV0DevelopmentPortfolioReplayV1",
        "status": "DEVELOPMENT_MEASUREMENT_NOT_PROMOTION_ELIGIBLE",
        "dataset_seal_payload_sha256": "c522f9b7ff340cbc0c6601c6af0b4459ef5277aaa07a7163bbabee5f1af0efe1",
        "ledger_payload_sha256": "b8ff999e1829dbeee8b6974c0729e2b5e08ac5ea4bffe3a9a914916fe145208e",
        "scope": {"start": START, "end_exclusive": DEVELOPMENT_END, "symbols": list(DEFAULT_SYMBOLS)},
        "allocator": {
            "max_positions": MAX_POSITIONS,
            "max_aggregate_risk": MAX_AGGREGATE_RISK,
            "max_direction_risk": MAX_DIRECTION_RISK,
            "correlation_hours": CORRELATION_HOURS,
            "correlation_threshold_abs": CORRELATION_THRESHOLD,
            "max_cluster_positions": MAX_CLUSTER_POSITIONS,
            "max_cluster_risk": MAX_CLUSTER_RISK,
        },
        "limitations": [
            "fixed-core-10 liquidity rank is not survivorship-free",
            "historical account fee tier unavailable; conservative 5 bps per side used",
            "no bootstrap confidence interval until a Development candidate passes economic sign gates",
            "validation and holdout not read",
        ],
        "cost_model": {"fee_per_side": FEE, "price_adverse_per_side": PRICE_ADVERSE, "stress_multiplier": STRESS_MULTIPLIER},
        "trials": reports,
        "episodes": all_episodes,
    }
    result["report_payload_sha256"] = canonical_sha256(result)
    _atomic_write(args.output, json.dumps(result, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({
        "output": str(args.output),
        "report_payload_sha256": result["report_payload_sha256"],
        "trial_metrics": [{"trial_id": item["trial"]["trial_id"], **item["metrics"], "allocator_rejections": item["allocator_rejections"]} for item in reports],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

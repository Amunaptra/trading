from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .acquire_official_funding import DEFAULT_SYMBOLS, _atomic_write
from .feature_engine import align_completed_4h, build_causal_features
from .historical_dataset import derive_closed_4h, load_monthly_1h, load_monthly_funding
from .models import canonical_sha256


START = "2025-02-01T00:00:00+00:00"
DEVELOPMENT_END = "2025-12-26T00:00:00+00:00"
PRICE_ADVERSE = 0.0008  # spread 3 bps + slippage 5 bps, per side
FEE = 0.0005
STRESS_MULTIPLIER = 1.5


@dataclass(frozen=True)
class Trial:
    trial_id: str
    horizons: tuple[int, int, int]
    threshold: float
    atr_multiple: float


def trials() -> list[Trial]:
    return [
        Trial(f"{hid}_T{threshold:.2f}_ATR{atr:.1f}", horizons, threshold, atr)
        for hid, horizons in (("H1", (24, 72, 168)), ("H2", (12, 48, 168)))
        for threshold in (0.25, 0.40, 0.60)
        for atr in (2.5, 3.5)
    ]


def add_trial_score(frame: pd.DataFrame, trial: Trial) -> pd.DataFrame:
    out = frame.copy()
    columns = [f"mom.norm.{value}" for value in trial.horizons]
    out["trial.score"] = out[columns].mean(axis=1, skipna=False).clip(-3.0, 3.0)
    return out


def add_fixed_core_liquidity(frames: dict[str, pd.DataFrame]) -> None:
    medians: dict[str, pd.Series] = {}
    for symbol, frame in frames.items():
        day = (frame["open_time"] // 86_400_000).astype("int64")
        daily = frame.groupby(day)["quote_volume"].sum()
        completed_30d = daily.rolling(30, min_periods=30).median().shift(1)
        medians[symbol] = day.map(completed_30d).set_axis(frame.index)
    matrix = pd.DataFrame(medians)
    ranks = matrix.rank(axis=1, method="min", ascending=False, pct=True)
    for symbol, frame in frames.items():
        median = matrix[symbol]
        frame["liquidity.median_daily_quote_30d"] = median
        frame["liquidity.eligible"] = median.ge(10_000_000.0) & ranks[symbol].le(0.75)


def _fill(ref: float, side: str, entering: bool, stress: bool) -> float:
    adverse = PRICE_ADVERSE * (STRESS_MULTIPLIER if stress else 1.0)
    if (side == "LONG" and entering) or (side == "SHORT" and not entering):
        return ref * (1.0 + adverse)
    return ref * (1.0 - adverse)


def _episode_pnl(
    side: str,
    entry_ref: float,
    exit_ref: float,
    funding_cashflow_fraction: float,
    *,
    stress: bool,
) -> float:
    entry = _fill(entry_ref, side, True, stress)
    exit_price = _fill(exit_ref, side, False, stress)
    directional = (exit_price - entry) / entry_ref if side == "LONG" else (entry - exit_price) / entry_ref
    fee = FEE * (STRESS_MULTIPLIER if stress else 1.0)
    fees = fee * (entry / entry_ref + exit_price / entry_ref)
    return (directional - fees + funding_cashflow_fraction) * 10_000.0


def replay_symbol(
    symbol: str,
    aligned: pd.DataFrame,
    funding: pd.DataFrame,
    trial: Trial,
) -> list[dict[str, Any]]:
    frame = add_trial_score(aligned, trial).reset_index(drop=True)
    episodes: list[dict[str, Any]] = []
    cooldown_until = 0
    index = 0
    funding_ts = funding["timestamp"].to_numpy(dtype="int64")
    funding_rates = funding["funding_rate"].to_numpy(dtype="float64")
    while index < len(frame) - 1:
        row = frame.iloc[index]
        decision_time = int(row["close_time"])
        score = row["trial.score"]
        if (
            decision_time < cooldown_until
            or pd.isna(score)
            or not bool(row["core.valid"])
            or not bool(row["4h.core.valid"])
            or bool(row["shock.state"])
            or not bool(row["liquidity.eligible"])
        ):
            index += 1
            continue
        if float(score) >= trial.threshold:
            side = "LONG"
        elif float(score) <= -trial.threshold:
            side = "SHORT"
        else:
            index += 1
            continue
        entry_index = index + 1
        entry_row = frame.iloc[entry_index]
        entry_ref = float(entry_row["open"])
        atr = float(row["vol.atr.14"])
        risk_price = trial.atr_multiple * atr
        decision_reference = float(row["close"])
        decision_risk_bps = risk_price / decision_reference * 10_000.0
        if not math.isfinite(decision_risk_bps) or decision_risk_bps <= 0 or 26.0 / decision_risk_bps > 0.15:
            index += 1
            continue
        risk_bps = risk_price / entry_ref * 10_000.0
        stop = entry_ref - risk_price if side == "LONG" else entry_ref + risk_price
        best = entry_ref
        mfe = 0.0
        mae = 0.0
        exit_ref = float("nan")
        exit_reason = "DATA_END"
        exit_index = entry_index
        for cursor in range(entry_index, len(frame)):
            bar = frame.iloc[cursor]
            if side == "LONG":
                if float(bar["low"]) <= stop:
                    exit_ref = min(float(bar["open"]), stop)
                    exit_reason = "PROTECTIVE_STOP"
                    exit_index = cursor
                    break
                mfe = max(mfe, (float(bar["high"]) - entry_ref) / risk_price)
                mae = min(mae, (float(bar["low"]) - entry_ref) / risk_price)
                best = max(best, float(bar["high"]))
                proposed = best - trial.atr_multiple * float(bar["vol.atr.14"])
                if math.isfinite(proposed):
                    stop = max(stop, proposed)
            else:
                if float(bar["high"]) >= stop:
                    exit_ref = max(float(bar["open"]), stop)
                    exit_reason = "PROTECTIVE_STOP"
                    exit_index = cursor
                    break
                mfe = max(mfe, (entry_ref - float(bar["low"])) / risk_price)
                mae = min(mae, (entry_ref - float(bar["high"])) / risk_price)
                best = min(best, float(bar["low"]))
                proposed = best + trial.atr_multiple * float(bar["vol.atr.14"])
                if math.isfinite(proposed):
                    stop = min(stop, proposed)
            score_now = float(bar["trial.score"]) if not pd.isna(bar["trial.score"]) else float("nan")
            zero_cross = (side == "LONG" and score_now < 0) or (side == "SHORT" and score_now > 0)
            max_hold = cursor - entry_index + 1 >= 336
            if zero_cross or max_hold:
                if cursor + 1 >= len(frame):
                    break
                exit_index = cursor + 1
                exit_ref = float(frame.iloc[exit_index]["open"])
                exit_reason = "ZERO_CROSS" if zero_cross else "MAX_HOLD"
                break
        if not math.isfinite(exit_ref):
            break
        entry_time = int(entry_row["open_time"])
        exit_time = int(frame.iloc[exit_index]["open_time"])
        left = int(np.searchsorted(funding_ts, entry_time, side="right"))
        right = int(np.searchsorted(funding_ts, exit_time, side="right"))
        sign = 1.0 if side == "LONG" else -1.0
        funding_fraction = 0.0
        for timestamp, rate in zip(funding_ts[left:right], funding_rates[left:right]):
            close_rows = frame[frame["close_time"] <= int(timestamp)]
            mark = float(close_rows.iloc[-1]["close"]) if not close_rows.empty else entry_ref
            funding_fraction += -sign * float(rate) * mark / entry_ref
        gross_bps = ((exit_ref - entry_ref) / entry_ref if side == "LONG" else (entry_ref - exit_ref) / entry_ref) * 10_000.0
        net_base = _episode_pnl(side, entry_ref, exit_ref, funding_fraction, stress=False)
        net_stress = _episode_pnl(side, entry_ref, exit_ref, funding_fraction, stress=True)
        episodes.append({
            "trial_id": trial.trial_id,
            "symbol": symbol,
            "side": side,
            "decision_time": decision_time,
            "entry_time": entry_time,
            "exit_time": exit_time,
            "exit_reason": exit_reason,
            "entry_ref": entry_ref,
            "exit_ref": exit_ref,
            "risk_bps": risk_bps,
            "gross_bps": gross_bps,
            "net_base_bps": net_base,
            "net_stress_bps": net_stress,
            "net_base_r": net_base / risk_bps,
            "net_stress_r": net_stress / risk_bps,
            "funding_bps": funding_fraction * 10_000.0,
            "mfe_r": mfe,
            "mae_r": mae,
            "hold_hours": exit_index - entry_index + 1,
        })
        cooldown_hours = 6 if exit_reason == "PROTECTIVE_STOP" else 1
        cooldown_until = exit_time + cooldown_hours * 3_600_000
        index = exit_index + cooldown_hours
    return episodes


def _profit_factor(values: pd.Series) -> float | None:
    wins = float(values[values > 0].sum())
    losses = abs(float(values[values < 0].sum()))
    return wins / losses if losses > 0 else None


def summarize(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    if not episodes:
        return {"episode_count": 0}
    frame = pd.DataFrame(episodes).sort_values("exit_time")
    by_symbol = frame.groupby("symbol")["net_base_r"].sum()
    positive_total = float(by_symbol[by_symbol > 0].sum())
    concentration = float(by_symbol.max() / positive_total) if positive_total > 0 else None
    equity = frame["net_base_r"].cumsum()
    drawdown = equity - equity.cummax()
    return {
        "episode_count": len(frame),
        "gross_expectancy_bps": float(frame["gross_bps"].mean()),
        "net_base_expectancy_bps": float(frame["net_base_bps"].mean()),
        "net_stress_expectancy_bps": float(frame["net_stress_bps"].mean()),
        "net_base_expectancy_r": float(frame["net_base_r"].mean()),
        "net_stress_expectancy_r": float(frame["net_stress_r"].mean()),
        "hit_rate": float((frame["net_base_r"] > 0).mean()),
        "profit_factor": _profit_factor(frame["net_base_r"]),
        "max_drawdown_r_unallocated": abs(float(drawdown.min())),
        "median_mfe_r": float(frame["mfe_r"].median()),
        "median_mae_r": float(frame["mae_r"].median()),
        "median_hold_hours": float(frame["hold_hours"].median()),
        "stop_rate": float((frame["exit_reason"] == "PROTECTIVE_STOP").mean()),
        "max_positive_symbol_contribution": concentration,
        "long_count": int((frame["side"] == "LONG").sum()),
        "short_count": int((frame["side"] == "SHORT").sum()),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw: dict[str, pd.DataFrame] = {}
    aligned: dict[str, pd.DataFrame] = {}
    funding: dict[str, pd.DataFrame] = {}
    for symbol in DEFAULT_SYMBOLS:
        one = load_monthly_1h(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
        raw[symbol] = one
        one_features = build_causal_features(one, "1h")
        four_features = build_causal_features(derive_closed_4h(one), "4h")
        aligned[symbol] = align_completed_4h(one_features, four_features)
        funding[symbol] = load_monthly_funding(args.root, symbol, start_inclusive=START, end_exclusive=DEVELOPMENT_END)
    add_fixed_core_liquidity(aligned)
    reports = []
    all_episodes: list[dict[str, Any]] = []
    for trial in trials():
        episodes = []
        for symbol in DEFAULT_SYMBOLS:
            episodes.extend(replay_symbol(symbol, aligned[symbol], funding[symbol], trial))
        all_episodes.extend(episodes)
        reports.append({"trial": asdict(trial), "metrics": summarize(episodes)})
    result: dict[str, Any] = {
        "schema_version": "TrendV0DevelopmentReplayV1",
        "status": "DEVELOPMENT_MEASUREMENT_NOT_PROMOTION_ELIGIBLE",
        "dataset_seal_payload_sha256": "c522f9b7ff340cbc0c6601c6af0b4459ef5277aaa07a7163bbabee5f1af0efe1",
        "ledger_payload_sha256": "b8ff999e1829dbeee8b6974c0729e2b5e08ac5ea4bffe3a9a914916fe145208e",
        "scope": {"start": START, "end_exclusive": DEVELOPMENT_END, "symbols": list(DEFAULT_SYMBOLS)},
        "limitations": [
            "fixed-core-10 liquidity rank is not survivorship-free",
            "portfolio concurrency and correlation allocator not yet applied",
            "no bootstrap confidence interval in this stage",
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
        "trial_metrics": [{"trial_id": item["trial"]["trial_id"], **item["metrics"]} for item in reports],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

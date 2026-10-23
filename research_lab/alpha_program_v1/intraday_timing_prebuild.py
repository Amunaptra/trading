from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .development_replay import DEVELOPMENT_END, START
from .historical_dataset import load_monthly_1h


BASE_COST = 0.0026
STRESS_COST = 0.0039
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 57_003


@dataclass(frozen=True)
class HourPair:
    predictor_hour: int
    target_hour: int
    published_sign: int

    @property
    def trial_id(self) -> str:
        sign = "POS" if self.published_sign > 0 else "NEG"
        return f"H{self.predictor_hour:02d}_H{self.target_hour:02d}_{sign}"


FROZEN_PAIRS = (
    HourPair(3, 5, -1),
    HourPair(3, 15, -1),
    HourPair(3, 17, 1),
    HourPair(8, 22, 1),
    HourPair(10, 11, -1),
    HourPair(12, 13, -1),
    HourPair(22, 23, -1),
)


def _whole_week_bootstrap_ci(
    values: np.ndarray,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[float, float]:
    values = np.asarray(values, dtype="float64")
    if values.size < 14 or not np.isfinite(values).all():
        raise ValueError("at least 14 finite daily observations are required")
    blocks = [values[i : i + 7] for i in range(0, len(values), 7)]
    rng = np.random.default_rng(seed)
    means = np.empty(resamples, dtype="float64")
    for idx in range(resamples):
        chosen = rng.integers(0, len(blocks), size=len(blocks))
        sample = np.concatenate([blocks[item] for item in chosen])[: len(values)]
        means[idx] = float(sample.mean())
    low, high = np.quantile(means, [0.025, 0.975])
    return float(low), float(high)


def build_pair_observations(bars: pd.DataFrame, pair: HourPair) -> pd.DataFrame:
    required = {"open_time", "open", "close"}
    if not required.issubset(bars.columns):
        raise ValueError(f"missing required columns: {sorted(required - set(bars.columns))}")
    frame = bars.sort_values("open_time").copy()
    dt = pd.to_datetime(frame["open_time"], unit="ms", utc=True)
    frame["utc_day"] = dt.dt.floor("D")
    frame["hour_index"] = dt.dt.hour + 1
    frame["bar_return"] = frame["close"] / frame["open"] - 1.0
    predictor = frame.loc[frame["hour_index"] == pair.predictor_hour, ["utc_day", "bar_return"]]
    predictor = predictor.rename(columns={"bar_return": "predictor_return"})
    target = frame.loc[frame["hour_index"] == pair.target_hour, ["utc_day", "bar_return"]]
    target = target.rename(columns={"bar_return": "target_return"})
    joined = predictor.merge(target, on="utc_day", how="inner", validate="one_to_one")
    side = np.where(pair.published_sign * joined["predictor_return"] >= 0.0, 1.0, -1.0)
    joined["side"] = side.astype("int8")
    joined["gross_return"] = joined["side"] * joined["target_return"]
    joined["net_base_return"] = joined["gross_return"] - BASE_COST
    joined["net_stress_return"] = joined["gross_return"] - STRESS_COST
    return joined


def _profit_factor(values: np.ndarray) -> float | None:
    wins = float(values[values > 0].sum())
    losses = float(-values[values < 0].sum())
    return wins / losses if losses > 0 else None


def evaluate_pair(bars: pd.DataFrame, pair: HourPair) -> dict[str, object]:
    observations = build_pair_observations(bars, pair)
    net = observations["net_base_return"].to_numpy(dtype="float64")
    low, high = _whole_week_bootstrap_ci(net)
    gross_mean = float(observations["gross_return"].mean())
    net_mean = float(net.mean())
    stress_mean = float(observations["net_stress_return"].mean())
    passed = net_mean > 0.0 and low > 0.0 and stress_mean >= 0.0
    return {
        "trial_id": pair.trial_id,
        "predictor_hour": pair.predictor_hour,
        "target_hour": pair.target_hour,
        "published_sign": pair.published_sign,
        "observation_count": int(len(observations)),
        "gross_expectancy_bps": gross_mean * 10_000.0,
        "net_base_expectancy_bps": net_mean * 10_000.0,
        "net_stress_expectancy_bps": stress_mean * 10_000.0,
        "net_base_ci95_bps": [low * 10_000.0, high * 10_000.0],
        "net_base_profit_factor": _profit_factor(net),
        "pass_prebuild": passed,
    }


def build_report(bars: pd.DataFrame) -> dict[str, object]:
    trials = [evaluate_pair(bars, pair) for pair in FROZEN_PAIRS]
    passing = [item["trial_id"] for item in trials if item["pass_prebuild"]]
    report: dict[str, object] = {
        "schema_version": "intraday_timing_prebuild_v1",
        "hypothesis_id": "HYP-INTRADAY-HOUR-PAIR-0003-V0",
        "scope": {
            "symbol": "BTCUSDT",
            "start": START,
            "end_exclusive": DEVELOPMENT_END,
            "partition": "DEVELOPMENT_ONLY",
            "validation_read": False,
            "holdout_read": False,
        },
        "costs": {
            "base_round_trip_bps": BASE_COST * 10_000.0,
            "stress_round_trip_bps": STRESS_COST * 10_000.0,
        },
        "bootstrap": {
            "method": "whole_7_calendar_day_blocks",
            "resamples": BOOTSTRAP_RESAMPLES,
            "seed": BOOTSTRAP_SEED,
        },
        "trials": trials,
        "passing_trials": passing,
        "verdict": (
            "PASS_TO_FULL_FALSIFIABILITY_BUILD"
            if passing
            else "REJECT_PREBUILD_ECONOMICS"
        ),
        "runtime_authority": "NONE",
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":")).encode()
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Development-only intraday timing prebuild gate")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    bars = load_monthly_1h(
        args.root,
        "BTCUSDT",
        start_inclusive=START,
        end_exclusive=DEVELOPMENT_END,
    )
    report = build_report(bars)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

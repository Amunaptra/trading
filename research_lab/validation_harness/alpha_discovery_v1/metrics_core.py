from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Iterable

import numpy as np
import pandas as pd


def benjamini_hochberg(
    p_values: dict[str, float],
) -> dict[str, float]:
    if not p_values:
        return {}
    ordered = sorted(p_values.items(), key=lambda item: (item[1], item[0]))
    count = len(ordered)
    adjusted: dict[str, float] = {}
    running = 1.0
    for reverse_index in range(count - 1, -1, -1):
        key, p_value = ordered[reverse_index]
        rank = reverse_index + 1
        running = min(running, float(p_value) * count / rank)
        adjusted[key] = min(1.0, running)
    return adjusted


def spearman_rank_ic(
    frame: pd.DataFrame,
    score_column: str,
    target_column: str,
) -> pd.DataFrame:
    rows = []
    for decision_time, group in frame.groupby("decision_time", sort=True):
        defined = group[[score_column, target_column]].dropna()
        if len(defined) < 3:
            continue
        ic = defined[score_column].corr(defined[target_column], method="spearman")
        if np.isfinite(ic):
            rows.append(
                {
                    "decision_time": int(decision_time),
                    "rank_ic": float(ic),
                    "symbols": int(len(defined)),
                }
            )
    return pd.DataFrame(rows)


def block_bootstrap_mean_ci(
    values: Iterable[float],
    cluster_keys: Iterable[str],
    *,
    seed: int = 1701,
    draws: int = 10_000,
) -> dict[str, float | int | None]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for key, value in zip(cluster_keys, values):
        if np.isfinite(value):
            grouped[str(key)].append(float(value))
    if not grouped:
        return {"low_95": None, "high_95": None, "cluster_count": 0}
    sums = np.asarray(
        [sum(grouped[key]) for key in sorted(grouped)],
        dtype="float64",
    )
    counts = np.asarray(
        [len(grouped[key]) for key in sorted(grouped)],
        dtype="float64",
    )
    if len(sums) == 1:
        mean = float(sums[0] / counts[0])
        return {"low_95": mean, "high_95": mean, "cluster_count": 1}
    rng = np.random.default_rng(seed)
    sampled = rng.integers(0, len(sums), size=(draws, len(sums)))
    means = sums[sampled].sum(axis=1) / counts[sampled].sum(axis=1)
    return {
        "low_95": float(np.quantile(means, 0.025)),
        "high_95": float(np.quantile(means, 0.975)),
        "cluster_count": int(len(sums)),
    }


def economic_metrics(
    records: list[dict[str, Any]],
    *,
    cluster_key: str = "utc_day",
) -> dict[str, Any]:
    net = [float(record["cost"]["net_usdt"]) for record in records]
    gross = [float(record["cost"]["directional_pnl_usdt"]) for record in records]
    stress = [
        float(record["cost_stress_1_5x"]["net_usdt"])
        for record in records
    ]
    fees = [float(record["cost"]["fee_total_usdt"]) for record in records]
    funding = [float(record["cost"]["funding_usdt"]) for record in records]
    wins = sum(value for value in net if value > 0)
    losses = -sum(value for value in net if value < 0)
    cluster_keys = [
        str(record.get(cluster_key, int(record["decision_time"]) // 86_400_000))
        for record in records
    ]
    return {
        "n": len(records),
        "gross_sum_normalized_usdt": float(sum(gross)),
        "net_sum_normalized_usdt": float(sum(net)),
        "net_expectancy_per_1usdt_notional": (
            float(np.mean(net)) if net else None
        ),
        "net_expectancy_cluster_95ci": block_bootstrap_mean_ci(
            net,
            cluster_keys,
        ),
        "fee_sum_normalized_usdt": float(sum(fees)),
        "funding_sum_normalized_usdt": float(sum(funding)),
        "profit_factor": (
            wins / losses if losses > 0 else (None if wins == 0 else "INF")
        ),
        "cost_stress_1_5x_expectancy": (
            float(np.mean(stress)) if stress else None
        ),
        "win_rate": (
            sum(value > 0 for value in net) / len(net) if net else None
        ),
    }


def concentration(
    records: list[dict[str, Any]],
) -> dict[str, dict[str, float]]:
    if not records:
        return {"symbol": {}, "utc_day": {}, "regime": {}, "utc_week": {}}
    buckets: dict[str, Counter[str]] = {
        "symbol": Counter(),
        "utc_day": Counter(),
        "regime": Counter(),
        "utc_week": Counter(),
    }
    total = 0.0
    for record in records:
        weight = abs(float(record["cost"]["net_usdt"]))
        total += weight
        buckets["symbol"][str(record["symbol"])] += weight
        buckets["utc_day"][str(record.get("utc_day", ""))] += weight
        buckets["regime"][str(record.get("market_regime", ""))] += weight
        buckets["utc_week"][str(record.get("utc_week", ""))] += weight
    denominator = total or 1.0
    return {
        name: {
            key: value / denominator
            for key, value in counter.most_common()
        }
        for name, counter in buckets.items()
    }

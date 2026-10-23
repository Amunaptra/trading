from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd


def iso_to_ms(value: str) -> int:
    return int(
        datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000
    )


@dataclass(frozen=True)
class Fold:
    name: str
    train_start_ms: int
    train_end_ms: int
    purge_start_ms: int
    purge_end_ms: int
    validation_start_ms: int
    validation_end_ms: int


def folds_from_contract(contract: dict[str, Any]) -> list[Fold]:
    folds = []
    for name, values in contract["folds"].items():
        folds.append(
            Fold(
                name=name,
                train_start_ms=iso_to_ms(values["train"][0]),
                train_end_ms=iso_to_ms(values["train"][1]),
                purge_start_ms=iso_to_ms(values["purge"][0]),
                purge_end_ms=iso_to_ms(values["purge"][1]),
                validation_start_ms=iso_to_ms(values["validation"][0]),
                validation_end_ms=iso_to_ms(values["validation"][1]),
            )
        )
    return folds


def time_slice(
    frame: pd.DataFrame,
    start_ms: int,
    end_ms: int,
) -> pd.DataFrame:
    return frame[
        (frame["decision_time"] >= start_ms)
        & (frame["decision_time"] < end_ms)
    ].copy()


def cross_section_top1(
    frame: pd.DataFrame,
    score_column: str,
) -> pd.DataFrame:
    defined = frame.dropna(subset=[score_column]).copy()
    if defined.empty:
        return defined
    defined["_abs_score"] = defined[score_column].abs()
    ordered = defined.sort_values(
        ["decision_time", "_abs_score", "symbol"],
        ascending=[True, False, True],
        kind="mergesort",
    )
    return (
        ordered.drop_duplicates("decision_time", keep="first")
        .drop(columns="_abs_score")
        .reset_index(drop=True)
    )


def fit_no_trade_threshold(
    train: pd.DataFrame,
    score_column: str,
    quantile: float,
) -> dict[str, float | int]:
    values = train[score_column].abs().dropna().to_numpy(dtype="float64")
    if not len(values):
        raise RuntimeError(f"no train eligible scores for {score_column}")
    return {
        "threshold": float(np.quantile(values, quantile, method="linear")),
        "quantile": float(quantile),
        "train_eligible_rows": int(len(values)),
    }


def select_validation_top1(
    validation: pd.DataFrame,
    score_column: str,
    threshold: float,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = cross_section_top1(validation, score_column)
    selected = raw[
        raw[score_column].abs().ge(float(threshold))
        & raw[score_column].ne(0.0)
    ].copy()
    selected["side"] = np.where(selected[score_column].gt(0.0), "long", "short")
    return raw, selected.reset_index(drop=True)


def newey_west_mean_test(
    values: list[float] | np.ndarray,
    max_lag: int,
) -> dict[str, float | int | None]:
    array = np.asarray(values, dtype="float64")
    array = array[np.isfinite(array)]
    count = len(array)
    if count < 2:
        return {
            "n": count,
            "mean": float(array.mean()) if count else None,
            "standard_error": None,
            "t_stat": None,
            "p_one_sided": None,
            "max_lag": int(max_lag),
        }
    centered = array - array.mean()
    long_run_variance = float(centered @ centered / count)
    effective_lag = min(int(max_lag), count - 1)
    for lag in range(1, effective_lag + 1):
        weight = 1.0 - lag / (effective_lag + 1.0)
        covariance = float(centered[lag:] @ centered[:-lag] / count)
        long_run_variance += 2.0 * weight * covariance
    standard_error = math.sqrt(max(long_run_variance, 0.0) / count)
    t_stat = float(array.mean() / standard_error) if standard_error > 0 else None
    p_value = (
        0.5 * math.erfc(t_stat / math.sqrt(2.0))
        if t_stat is not None
        else None
    )
    return {
        "n": count,
        "mean": float(array.mean()),
        "standard_error": standard_error,
        "t_stat": t_stat,
        "p_one_sided": p_value,
        "max_lag": effective_lag,
    }


def ic_diagnostics(ic_rows: pd.DataFrame, max_lag: int) -> dict[str, Any]:
    if ic_rows.empty:
        return {
            **newey_west_mean_test([], max_lag),
            "positive_utc_week_fraction": None,
            "utc_weeks": 0,
        }
    frame = ic_rows.copy()
    frame["utc_week"] = pd.to_datetime(
        frame["decision_time"],
        unit="ms",
        utc=True,
    ).dt.strftime("%G-W%V")
    weekly = frame.groupby("utc_week")["rank_ic"].mean()
    values = frame["rank_ic"].to_numpy(dtype="float64")
    centered = values - values.mean()
    count = len(values)
    long_run_variance = float(centered @ centered / count)
    effective_lag = min(int(max_lag), count - 1)
    fold_values = (
        frame["fold"].astype(str).to_numpy()
        if "fold" in frame
        else np.full(count, "single", dtype=object)
    )
    for lag in range(1, effective_lag + 1):
        same_fold = fold_values[lag:] == fold_values[:-lag]
        covariance = float(
            (centered[lag:][same_fold] * centered[:-lag][same_fold]).sum()
            / count
        )
        weight = 1.0 - lag / (effective_lag + 1.0)
        long_run_variance += 2.0 * weight * covariance
    standard_error = math.sqrt(max(long_run_variance, 0.0) / count)
    t_stat = float(values.mean() / standard_error) if standard_error > 0 else None
    p_value = (
        0.5 * math.erfc(t_stat / math.sqrt(2.0))
        if t_stat is not None
        else None
    )
    return {
        "n": count,
        "mean": float(values.mean()),
        "standard_error": standard_error,
        "t_stat": t_stat,
        "p_one_sided": p_value,
        "max_lag": effective_lag,
        "fold_boundary_covariance": "excluded",
        "positive_utc_week_fraction": float((weekly > 0.0).mean()),
        "utc_weeks": int(len(weekly)),
    }

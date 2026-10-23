from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd


def _weighted_mean(
    frame: pd.DataFrame,
    terms: list[dict[str, Any]],
) -> pd.Series:
    columns = [str(term["column"]) for term in terms]
    missing = sorted(set(columns) - set(frame.columns))
    if missing:
        raise ValueError(f"missing scorer columns: {missing}")
    coefficients = np.asarray(
        [float(term["coefficient"]) for term in terms],
        dtype="float64",
    )
    if not np.all(np.isfinite(coefficients)) or np.sum(np.abs(coefficients)) == 0:
        raise ValueError("invalid scorer coefficients")
    values = frame[columns].astype("float64")
    defined = values.notna().all(axis=1)
    result = pd.Series(np.nan, index=frame.index, dtype="float64")
    result.loc[defined] = (
        values.loc[defined].to_numpy() @ coefficients
    ) / np.sum(np.abs(coefficients))
    return result.clip(-1.0, 1.0)


def _confirmation_score(
    frame: pd.DataFrame,
    config: Mapping[str, Any],
) -> pd.Series:
    anchor_column = str(config["price_anchor"])
    if anchor_column not in frame:
        raise ValueError(f"missing price anchor: {anchor_column}")
    confirmation = _weighted_mean(
        frame,
        list(config["confirmation_terms"]),
    )
    anchor = frame[anchor_column].astype("float64")
    confirmation_strength = (confirmation + 1.0) / 2.0
    eligible = anchor.notna() & confirmation_strength.notna()
    result = pd.Series(np.nan, index=frame.index, dtype="float64")
    result.loc[eligible] = (
        np.sign(anchor.loc[eligible])
        * anchor.loc[eligible].abs()
        * confirmation_strength.loc[eligible]
    )
    return result.clip(-1.0, 1.0)


def _positioning_score(
    frame: pd.DataFrame,
    config: Mapping[str, Any],
) -> pd.Series:
    required = {
        str(config["price_anchor"]),
        str(config["oi_rank"]),
        str(config["oi_raw"]),
        str(config["funding_veto"]["column"]),
    }
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"missing positioning columns: {missing}")
    anchor = frame[str(config["price_anchor"])].astype("float64")
    oi_rank = frame[str(config["oi_rank"])].astype("float64")
    oi_raw = frame[str(config["oi_raw"])].astype("float64")
    funding = frame[str(config["funding_veto"]["column"])].astype("float64")
    threshold = float(config["funding_veto"]["absolute_threshold"])
    crowded = (
        funding.abs().ge(threshold)
        & np.sign(funding).eq(np.sign(anchor))
    )
    eligible = (
        anchor.notna()
        & oi_rank.notna()
        & oi_raw.gt(0.0)
        & ~crowded
    )
    confirmation_strength = (oi_rank + 1.0) / 2.0
    result = pd.Series(np.nan, index=frame.index, dtype="float64")
    result.loc[eligible] = (
        np.sign(anchor.loc[eligible])
        * anchor.loc[eligible].abs()
        * confirmation_strength.loc[eligible]
    )
    return result.clip(-1.0, 1.0)


def score_families(
    panel: pd.DataFrame,
    families: Mapping[str, Mapping[str, Any]],
) -> pd.DataFrame:
    scored = panel.copy()
    for name, config in families.items():
        formula = str(config["formula"])
        if formula == "mean":
            score = _weighted_mean(scored, list(config["terms"]))
        elif formula == "price_direction_times_positive_confirmation":
            score = _confirmation_score(scored, config)
        elif formula == "price_direction_times_positive_oi_confirmation":
            score = _positioning_score(scored, config)
        else:
            raise ValueError(f"unsupported family formula: {formula}")
        eligibility = scored["btc_exact_bar"].fillna(False).astype(bool)
        if name == "relative_strength_continuation":
            eligibility &= (
                scored["regular_25"].fillna(False)
                & scored["btc_regular_13"].fillna(False)
            )
        elif name == "residual_mean_reversion":
            eligibility &= (
                scored["regular_62"].fillna(False)
                & scored["btc_regular_62"].fillna(False)
            )
        elif name == "volume_confirmed_participation":
            eligibility &= scored["regular_49"].fillna(False)
        elif name == "taker_flow_confirmation":
            eligibility &= (
                scored["regular_5"].fillna(False)
                & scored["quote_volume"].gt(0.0)
            )
        elif name == "volatility_expansion":
            eligibility &= scored["regular_26"].fillna(False)
        elif name == "positioning_confirmation":
            eligibility &= (
                scored["regular_5"].fillna(False)
                & scored["oi_regular_6h"].fillna(False)
                & scored["oi_asof_age_ms"].le(30 * 60 * 1000)
                & scored["funding_asof_age_ms"].le(9 * 60 * 60 * 1000)
                & scored["funding_z30"].notna()
            )
        score = score.where(eligibility)
        family_count = score.notna().groupby(scored["decision_time"]).transform("sum")
        score = score.where(family_count.ge(50))
        scored[f"eligible_count__{name}"] = family_count.astype("int64")
        scored[f"score__{name}"] = score
    return scored

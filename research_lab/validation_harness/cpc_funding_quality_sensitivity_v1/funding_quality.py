"""Pure funding quality classification for the CPC sensitivity experiment.

This module has no runtime, exchange, V4, configuration, or Collector imports.
It preserves an undefined raw z-score as ``None`` and exposes a separate
decision signal only for valid windows.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from numbers import Real
from typing import Any


SCHEMA_VERSION = "CPCFundingQualityClassificationV1"
MIN_PRIOR_OBSERVATIONS = 20
MAX_PRIOR_OBSERVATIONS = 30


def _base_result(quality: str) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "quality": quality,
        "raw_funding_rate": None,
        "raw_funding_z30": None,
        "decision_funding_signal": None,
        "decision_eligible": False,
        "prior_observation_count": None,
        "absolute_funding_telemetry": None,
    }


def _value_kind(value: object) -> str:
    if value is None:
        return "MISSING"
    if isinstance(value, bool) or not isinstance(value, Real):
        return "INVALID_INPUT"
    if not math.isfinite(float(value)):
        return "NONFINITE"
    return "FINITE"


def _absolute_telemetry(rate: float) -> dict[str, float | str]:
    direction = "POSITIVE" if rate > 0.0 else "NEGATIVE" if rate < 0.0 else "ZERO"
    return {
        "current_rate": rate,
        "absolute_rate": abs(rate),
        "direction": direction,
        "authority": "TELEMETRY_ONLY",
    }


def classify_funding_quality(
    current_funding_rate: object,
    prior_funding_rates: Sequence[object] | None,
) -> dict[str, Any]:
    """Classify one current settlement against its strictly-prior window.

    The caller owns temporal ordering and must provide between 20 and 30 prior
    observations. Missing/invalid observations are never dropped or imputed.
    Population standard deviation (``ddof=0``) matches the frozen CPC formula.
    """

    current_kind = _value_kind(current_funding_rate)
    if current_kind != "FINITE":
        return _base_result(current_kind)

    current = float(current_funding_rate)
    telemetry = _absolute_telemetry(current)

    if prior_funding_rates is None:
        result = _base_result("MISSING")
        result.update(
            raw_funding_rate=current,
            absolute_funding_telemetry=telemetry,
        )
        return result
    if isinstance(prior_funding_rates, (str, bytes)) or not isinstance(
        prior_funding_rates, Sequence
    ):
        result = _base_result("INVALID_INPUT")
        result.update(
            raw_funding_rate=current,
            absolute_funding_telemetry=telemetry,
        )
        return result

    prior_count = len(prior_funding_rates)
    common = {
        "raw_funding_rate": current,
        "prior_observation_count": prior_count,
        "absolute_funding_telemetry": telemetry,
    }
    if prior_count == 0:
        result = _base_result("MISSING")
        result.update(common)
        return result
    if prior_count > MAX_PRIOR_OBSERVATIONS:
        result = _base_result("INVALID_INPUT")
        result.update(common)
        return result

    kinds = [_value_kind(value) for value in prior_funding_rates]
    if "MISSING" in kinds:
        result = _base_result("MISSING")
        result.update(common)
        return result
    if "NONFINITE" in kinds:
        result = _base_result("NONFINITE")
        result.update(common)
        return result
    if "INVALID_INPUT" in kinds:
        result = _base_result("INVALID_INPUT")
        result.update(common)
        return result
    if prior_count < MIN_PRIOR_OBSERVATIONS:
        result = _base_result("INSUFFICIENT_HISTORY")
        result.update(common)
        return result

    prior = [float(value) for value in prior_funding_rates]
    mean = statistics.fmean(prior)
    population_std = statistics.pstdev(prior, mu=mean)
    if population_std == 0.0:
        result = _base_result("NO_VARIATION")
        result.update(
            **common,
            decision_funding_signal=0.0,
            decision_eligible=True,
        )
        return result

    zscore = (current - mean) / population_std
    result = _base_result("OK")
    result.update(
        **common,
        raw_funding_z30=zscore,
        decision_funding_signal=zscore,
        decision_eligible=True,
    )
    return result


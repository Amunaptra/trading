#!/usr/bin/env python3
"""Pure, read-only strategy-health evaluator.

No automatic mechanism in this codebase reads a closed-trade record and
restricts new entries when recent realized performance leaves a
pre-registered envelope. Every existing stop (engine_controls.disabled_engines,
*.automatic_execution_enabled flags) is manual, set and cleared by a human
editing a file. v1.2's target architecture (.audit_mimari_v1_2.txt, section
20.1) named this "Strategy Health: NORMAL -> REDUCED -> QUARANTINED" as a
core, non-optional runtime component; it was never implemented for any
decision engine.

evaluate_strategy_health() can only ever report one of three states: NORMAL,
QUARANTINED or INSUFFICIENT_SAMPLE. It never reads live state, never writes
anything, and never grants execution authority -- it is asymmetric by
construction. A caller that wants to act on QUARANTINED (for example, by
forcing an automatic_execution_enabled flag to false) must do so explicitly;
this module cannot flip that flag itself and exposes no such side effect.

Thresholds (lookback_trades, min_expectancy_r, max_drawdown_r, min_sample)
are required keyword arguments, not defaults. They are calibration choices
that must come from a specific engine's own pre-registered research/
promotion contract (see docs/arch/alpha_program_v1/ResearchProtocolV1.md),
never invented by this module -- the whole point is not to repeat CPC V7's
pattern of asserting a threshold with no empirical or causal basis.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Mapping, Sequence


def evaluate_strategy_health(
    closed_trades: Sequence[Mapping[str, Any]],
    *,
    lookback_trades: int,
    min_expectancy_r: Decimal,
    max_drawdown_r: Decimal,
    min_sample: int,
) -> dict[str, Any]:
    if lookback_trades <= 0:
        raise ValueError("lookback_trades_must_be_positive")
    if min_sample <= 0:
        raise ValueError("min_sample_must_be_positive")
    if max_drawdown_r <= 0:
        raise ValueError("max_drawdown_r_must_be_positive")

    ordered = sorted(closed_trades, key=lambda row: int(row["closed_at_ms"]))
    window = ordered[-lookback_trades:]
    sample_n = len(window)

    if sample_n < min_sample:
        return {
            "state": "INSUFFICIENT_SAMPLE",
            "sample_n": sample_n,
            "rolling_expectancy_r": None,
            "max_drawdown_r": None,
            "reasons": ["insufficient_sample"],
        }

    r_values = [Decimal(str(row["net_r"])) for row in window]
    rolling_expectancy_r = sum(r_values, Decimal("0")) / Decimal(len(r_values))

    cumulative = Decimal("0")
    peak = Decimal("0")
    max_drawdown_observed = Decimal("0")
    for r in r_values:
        cumulative += r
        peak = max(peak, cumulative)
        max_drawdown_observed = max(max_drawdown_observed, peak - cumulative)

    reasons: list[str] = []
    if rolling_expectancy_r < min_expectancy_r:
        reasons.append("expectancy_below_floor")
    if max_drawdown_observed > max_drawdown_r:
        reasons.append("drawdown_exceeds_envelope")

    return {
        "state": "QUARANTINED" if reasons else "NORMAL",
        "sample_n": sample_n,
        "rolling_expectancy_r": rolling_expectancy_r,
        "max_drawdown_r": max_drawdown_observed,
        "reasons": reasons,
    }

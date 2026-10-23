"""Canonical regime module: single source for regime labels (Faz 2 bridge).

Re-exports the frozen MarketRegimeV1 regime functions from the sealed
trend_continuation_pullback_v1.regime_labeler so both the generic runner and
the alpha_discovery regime_panel converge on ONE implementation.
"""
from research_lab.validation_harness.trend_continuation_pullback_v1.regime_labeler import (
    apply_regime_labels,
    asof_regime,
    compute_regime_features,
    fit_train_thresholds,
    write_thresholds,
)

__all__ = [
    "compute_regime_features",
    "fit_train_thresholds",
    "apply_regime_labels",
    "asof_regime",
    "write_thresholds",
]

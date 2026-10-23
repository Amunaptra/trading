"""Development-only data access for this lab. Fails closed on Validation/Holdout.

Loading is delegated to the existing, already-tested archive readers in
``research_lab/alpha_program_v1/historical_dataset.py`` (pure I/O, not
alpha-specific) so this module does not re-implement zip/contiguity parsing.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from research_lab.alpha_program_v1.feature_engine import build_causal_features
from research_lab.alpha_program_v1.historical_dataset import load_monthly_1h, load_monthly_funding

from .partitions import partition_plan, require_development_window
from .spec_b1 import CORE_10_SYMBOLS


def load_symbol_development_bars(
    root: Path,
    symbol: str,
    *,
    with_market_context_features: bool = False,
    allow_validation: bool = False,
    allow_holdout: bool = False,
) -> pd.DataFrame:
    """Load one symbol's closed 1h Development-window bars.

    Raises ``PartitionAccessError`` if the resolved window is not entirely
    inside Development, unless a later, explicit action sets
    ``allow_validation``/``allow_holdout``.
    """

    plan = partition_plan()
    start = plan["development"]["start_inclusive"]
    end_exclusive = plan["development"]["end_exclusive"]
    require_development_window(start, end_exclusive, allow_validation=allow_validation, allow_holdout=allow_holdout)
    bars = load_monthly_1h(root, symbol, start_inclusive=start, end_exclusive=end_exclusive)
    if with_market_context_features:
        bars = build_causal_features(bars, "1h")
    return bars


def load_symbol_development_funding(
    root: Path,
    symbol: str,
    *,
    allow_validation: bool = False,
    allow_holdout: bool = False,
) -> pd.DataFrame:
    plan = partition_plan()
    start = plan["development"]["start_inclusive"]
    end_exclusive = plan["development"]["end_exclusive"]
    require_development_window(start, end_exclusive, allow_validation=allow_validation, allow_holdout=allow_holdout)
    return load_monthly_funding(root, symbol, start_inclusive=start, end_exclusive=end_exclusive)


def core_10_symbols() -> tuple[str, ...]:
    return CORE_10_SYMBOLS

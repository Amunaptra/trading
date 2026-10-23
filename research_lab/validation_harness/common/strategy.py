from __future__ import annotations

from dataclasses import dataclass, field
from collections.abc import Mapping
from typing import Any, Protocol, runtime_checkable

import pandas as pd


@dataclass(frozen=True)
class Candidate:
    """One entry candidate a strategy proposes for outcome replay + costing.

    Abstention-first: a strategy signals NO_TRADE simply by NOT emitting a Candidate.
    """
    symbol: str
    side: str
    decision_time: int
    entry_time: int
    entry_index: int
    entry_price: float
    stop_price: float
    risk_r: float
    split: str
    market_regime: str
    opportunity_id: str
    meta: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class Strategy(Protocol):
    strategy_id: str
    seal_id: str

    def generate_candidates(
        self,
        symbol: str,
        bars_by_tf: dict[str, pd.DataFrame],
        regimes: pd.DataFrame,
    ) -> list[Candidate]:
        ...


@dataclass(frozen=True)
class UniverseSymbolData:
    bars_by_tf: Mapping[str, pd.DataFrame]
    funding: pd.DataFrame
    open_interest: pd.DataFrame
    membership_start_ms: int


@dataclass(frozen=True)
class UniverseInputs:
    symbols: Mapping[str, UniverseSymbolData]
    btc_bars_by_tf: Mapping[str, pd.DataFrame]
    regimes: pd.DataFrame


@dataclass(frozen=True)
class UniverseCandidateBatch:
    candidates: tuple[Candidate, ...]
    capacity_events: tuple[dict[str, Any], ...]
    exclusions: tuple[dict[str, Any], ...]
    baseline_candidates: Mapping[str, tuple[Candidate, ...]] = field(default_factory=dict)
    diagnostics: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class UniverseStrategy(Protocol):
    strategy_id: str
    seal_id: str
    required_timeframes: tuple[str, ...]

    def generate_universe_candidates(
        self,
        inputs: UniverseInputs,
    ) -> UniverseCandidateBatch:
        ...

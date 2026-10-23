"""RegimeGateV1: deterministic adapter over frozen MarketRegimeV1 (Faz 2).

Single source-of-truth mapping the frozen 9-label BTC-4h regime grid into the
{trend, range, chop, undefined} gate that directional and grid arms bind to.
MarketRegimeV1 is NOT modified; this layer only reads its labels.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import pandas as pd

from research_lab.validation_harness.common.regime import asof_regime

GATE_MAP_VERSION = "RegimeGateV1"


@dataclass(frozen=True)
class RegimeGateV1:
    gate: str          # "trend" | "range" | "chop" | "undefined"
    direction: str     # "up" | "down" | "none"
    map_version: str   # always "RegimeGateV1"
    reason: str
    source_label: str


# Frozen mapping table (map_version=RegimeGateV1). High-vol row => chop/risk_off.
_GATE_MAP: dict[str, tuple[str, str, str]] = {
    "up_low":       ("trend", "up",   "directional_low_or_normal_vol"),
    "up_normal":    ("trend", "up",   "directional_low_or_normal_vol"),
    "down_low":     ("trend", "down", "directional_low_or_normal_vol"),
    "down_normal":  ("trend", "down", "directional_low_or_normal_vol"),
    "range_low":    ("range", "none", "rangebound_low_or_normal_vol"),
    "range_normal": ("range", "none", "rangebound_low_or_normal_vol"),
    "up_high":      ("chop",  "none", "high_vol_row_maps_to_chop_risk_off"),
    "down_high":    ("chop",  "none", "high_vol_row_maps_to_chop_risk_off"),
    "range_high":   ("chop",  "none", "high_vol_row_maps_to_chop_risk_off"),
    "warmup_undefined": ("undefined", "none", "warmup_undefined_insufficient_history"),
}


def gate_for_label(label: str) -> RegimeGateV1:
    gate, direction, reason = _GATE_MAP.get(
        label, ("undefined", "none", "unknown_label_fail_safe")
    )
    return RegimeGateV1(
        gate=gate, direction=direction, map_version=GATE_MAP_VERSION,
        reason=reason, source_label=label,
    )


def gate_asof(market_regimes: pd.DataFrame, decision_time_ms: int) -> RegimeGateV1:
    """PIT-safe gate: reads the last CLOSED regime bar via the frozen asof_regime."""
    label = asof_regime(market_regimes, decision_time_ms)
    return gate_for_label(label)


def is_long_eligible(g: RegimeGateV1) -> bool:
    return g.gate == "trend" and g.direction == "up"


def is_short_eligible(g: RegimeGateV1) -> bool:
    return g.gate == "trend" and g.direction == "down"


def is_grid_eligible(g: RegimeGateV1) -> bool:
    return g.gate == "range"


@runtime_checkable
class SymbolRegimeOverlay(Protocol):
    """Extension point (Faz 3+): per-symbol overlay on top of the global gate.

    NOT implemented in Faz 2. A future overlay would refine the global
    RegimeGateV1 with per-symbol range/chop state. Documented here only to mark
    the architectural seam; nothing in Faz 2 constructs or calls it.
    """

    def refine(self, symbol: str, base: RegimeGateV1, decision_time_ms: int) -> RegimeGateV1:
        ...

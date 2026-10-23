"""Componentized, research-only transaction-cost accounting.

This module does not estimate costs and has no runtime/exchange authority.  It
only combines pre-observed or explicitly estimated components without hiding
them behind one round-trip scalar.  Legacy CostModelV1 remains authoritative
for already-sealed V1 experiments.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Iterable


class EvidenceQuality(str, Enum):
    ACTUAL = "ACTUAL"
    DECLARED = "DECLARED"
    ESTIMATED = "ESTIMATED"


class LiquidityRole(str, Enum):
    MAKER = "MAKER"
    TAKER = "TAKER"


@dataclass(frozen=True)
class CostComponent:
    """One non-negative friction component expressed in basis points."""

    bps: float
    quality: EvidenceQuality
    source_ref: str

    def __post_init__(self) -> None:
        if not isfinite(self.bps) or self.bps < 0:
            raise ValueError("cost component bps must be finite and non-negative")
        if not self.source_ref.strip():
            raise ValueError("every cost component requires source_ref provenance")


@dataclass(frozen=True)
class ExecutionLegCost:
    """Entry or exit cost for one instrument leg.

    ``funding_cashflow_bps`` is signed from the position's perspective:
    positive means funding received and negative means funding paid.
    """

    leg_id: str
    entry_role: LiquidityRole
    exit_role: LiquidityRole
    commission_entry: CostComponent
    commission_exit: CostComponent
    spread_entry: CostComponent
    spread_exit: CostComponent
    slippage_entry: CostComponent
    slippage_exit: CostComponent
    maker_adverse_entry: CostComponent
    maker_adverse_exit: CostComponent
    funding_cashflow_bps: float
    funding_source_ref: str
    entry_uses_executable_price: bool = False
    exit_uses_executable_price: bool = False

    def __post_init__(self) -> None:
        if not self.leg_id.strip():
            raise ValueError("leg_id is required")
        if not isfinite(self.funding_cashflow_bps):
            raise ValueError("funding cashflow must be finite")
        if not self.funding_source_ref.strip():
            raise ValueError("funding requires source_ref, including no-event evidence")
        if self.entry_uses_executable_price and self.spread_entry.bps:
            raise ValueError("entry spread would be double-counted with executable price")
        if self.exit_uses_executable_price and self.spread_exit.bps:
            raise ValueError("exit spread would be double-counted with executable price")
        if self.entry_role is LiquidityRole.TAKER and self.maker_adverse_entry.bps:
            raise ValueError("maker adverse-selection cannot be charged to taker entry")
        if self.exit_role is LiquidityRole.TAKER and self.maker_adverse_exit.bps:
            raise ValueError("maker adverse-selection cannot be charged to taker exit")

    @property
    def friction_bps(self) -> float:
        return sum(
            component.bps
            for component in (
                self.commission_entry,
                self.commission_exit,
                self.spread_entry,
                self.spread_exit,
                self.slippage_entry,
                self.slippage_exit,
                self.maker_adverse_entry,
                self.maker_adverse_exit,
            )
        )

    @property
    def all_in_cost_bps(self) -> float:
        return self.friction_bps - self.funding_cashflow_bps

    @property
    def evidence_quality(self) -> EvidenceQuality:
        qualities = {
            component.quality
            for component in (
                self.commission_entry,
                self.commission_exit,
                self.spread_entry,
                self.spread_exit,
                self.slippage_entry,
                self.slippage_exit,
                self.maker_adverse_entry,
                self.maker_adverse_exit,
            )
        }
        if EvidenceQuality.ESTIMATED in qualities:
            return EvidenceQuality.ESTIMATED
        if EvidenceQuality.DECLARED in qualities:
            return EvidenceQuality.DECLARED
        return EvidenceQuality.ACTUAL


@dataclass(frozen=True)
class CostResult:
    gross_bps: float
    friction_bps: float
    funding_cashflow_bps: float
    net_bps: float
    evidence_quality: EvidenceQuality
    leg_count: int


def apply_costs(gross_bps: float, legs: Iterable[ExecutionLegCost]) -> CostResult:
    """Apply independently supplied components to a gross return in bps."""

    if not isfinite(gross_bps):
        raise ValueError("gross_bps must be finite")
    materialized = tuple(legs)
    if not materialized:
        raise ValueError("at least one execution leg is required")
    friction = sum(leg.friction_bps for leg in materialized)
    funding = sum(leg.funding_cashflow_bps for leg in materialized)
    qualities = {leg.evidence_quality for leg in materialized}
    quality = (
        EvidenceQuality.ESTIMATED
        if EvidenceQuality.ESTIMATED in qualities
        else EvidenceQuality.DECLARED
        if EvidenceQuality.DECLARED in qualities
        else EvidenceQuality.ACTUAL
    )
    return CostResult(
        gross_bps=gross_bps,
        friction_bps=friction,
        funding_cashflow_bps=funding,
        net_bps=gross_bps - friction + funding,
        evidence_quality=quality,
        leg_count=len(materialized),
    )

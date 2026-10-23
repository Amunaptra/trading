"""Cost views for one B1 campaign: gross, componentized BASE/STRESS, legacy flat comparisons.

Commission/spread/slippage are declared as flat bps-of-notional rates, so
they do not need to be tracked per partial exit: because the TP1/TP2/TP3 and
final-exit fractions always sum to 1.0, one entry-side and one blended
exit-side rate already equals the correctly weighted sum across all tranches.
Only signed funding is genuinely path-dependent (it accrues on whatever
fraction of the position is still open at each funding timestamp), so it is
prorated leg-by-leg here.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from research_lab.alpha_program_v1.cost_model_v2 import (
    CostComponent,
    EvidenceQuality,
    ExecutionLegCost,
    LiquidityRole,
    apply_costs,
)

# Declared, source-referenced per-side rates. Spread/slippage are ESTIMATED:
# no historical BBO/depth exists for these symbols in this phase, so they
# must never be reported as ACTUAL_COST (per cost_model_v2_spec.md).
COMMISSION_BPS_PER_SIDE = 5.0  # DECLARED: Binance USD-M futures taker fee tier
SPREAD_BASE_BPS_PER_SIDE = 1.5  # ESTIMATED: median spread proxy
SLIPPAGE_BASE_BPS_PER_SIDE = 2.5  # ESTIMATED: median size-conditioned slippage proxy
SPREAD_STRESS_BPS_PER_SIDE = 3.0  # ESTIMATED: p95 spread proxy, independently declared
SLIPPAGE_STRESS_BPS_PER_SIDE = 5.0  # ESTIMATED: p95 size-conditioned slippage proxy

LEGACY_BASE_ROUND_TRIP_BPS = 26.0
LEGACY_STRESS_ROUND_TRIP_BPS = 39.0

FUNDING_SOURCE_REF = "official Binance USD-M monthly fundingRate archive, prorated by open position fraction"


def _last_closed_price(bars: pd.DataFrame, timestamp_ms: int) -> float:
    eligible = bars.loc[bars["close_time"] <= timestamp_ms]
    if eligible.empty:
        return float(bars.iloc[0]["open"])
    return float(eligible.iloc[-1]["close"])


def _open_fraction_schedule(legs: list[dict[str, Any]]) -> list[tuple[int, float]]:
    ordered = sorted(legs, key=lambda leg: leg["exit_time"])
    schedule: list[tuple[int, float]] = []
    cumulative_closed = 0.0
    for leg in ordered:
        cumulative_closed += leg["fraction"]
        schedule.append((leg["exit_time"], min(1.0, cumulative_closed)))
    return schedule


def _open_fraction_at(schedule: list[tuple[int, float]], timestamp_ms: int) -> float:
    closed = 0.0
    for exit_time, cumulative in schedule:
        if timestamp_ms > exit_time:
            closed = cumulative
    return max(0.0, 1.0 - closed)


def prorated_funding_bps(
    campaign: dict[str, Any],
    funding: pd.DataFrame,
    bars: pd.DataFrame,
) -> tuple[float, float]:
    """Return (base_signed_funding_bps, stress_adverse_only_funding_bps).

    BASE uses the fully signed, actually observed funding cashflow (ACTUAL
    evidence). STRESS keeps only cashflows that hurt the position ("adverse
    realized funding" per cost_model_v2_spec.md), zeroing out favorable ones.
    """

    side_sign = 1.0 if campaign["side"] == "LONG" else -1.0
    entry_time = campaign["entry_time"]
    entry_price = campaign["entry_price"]
    legs = campaign["legs"]
    final_exit_time = max(leg["exit_time"] for leg in legs)
    schedule = _open_fraction_schedule(legs)

    if funding.empty:
        return 0.0, 0.0

    events = funding[(funding["timestamp"] > entry_time) & (funding["timestamp"] <= final_exit_time)]
    base_bps = 0.0
    stress_bps = 0.0
    for _, event in events.iterrows():
        timestamp = int(event["timestamp"])
        rate = float(event["funding_rate"])
        open_fraction = _open_fraction_at(schedule, timestamp)
        if open_fraction <= 0.0:
            continue
        mark = _last_closed_price(bars, timestamp)
        cashflow_fraction = -side_sign * rate * (mark / entry_price) * open_fraction
        cashflow_bps = cashflow_fraction * 10_000.0
        base_bps += cashflow_bps
        stress_bps += min(cashflow_bps, 0.0)
    return base_bps, stress_bps


def _component(bps: float, quality: EvidenceQuality, source_ref: str) -> CostComponent:
    return CostComponent(bps=bps, quality=quality, source_ref=source_ref)


def build_cost_views(
    campaign: dict[str, Any],
    funding: pd.DataFrame,
    bars: pd.DataFrame,
) -> dict[str, Any]:
    gross_bps = campaign["gross_bps"]
    base_funding_bps, stress_funding_bps = prorated_funding_bps(campaign, funding, bars)

    base_leg = ExecutionLegCost(
        leg_id=f"{campaign['symbol']}_base",
        entry_role=LiquidityRole.TAKER,
        exit_role=LiquidityRole.TAKER,
        commission_entry=_component(COMMISSION_BPS_PER_SIDE, EvidenceQuality.DECLARED, "binance_usdm_taker_fee_tier"),
        commission_exit=_component(COMMISSION_BPS_PER_SIDE, EvidenceQuality.DECLARED, "binance_usdm_taker_fee_tier"),
        spread_entry=_component(SPREAD_BASE_BPS_PER_SIDE, EvidenceQuality.ESTIMATED, "median_spread_proxy_v1"),
        spread_exit=_component(SPREAD_BASE_BPS_PER_SIDE, EvidenceQuality.ESTIMATED, "median_spread_proxy_v1"),
        slippage_entry=_component(SLIPPAGE_BASE_BPS_PER_SIDE, EvidenceQuality.ESTIMATED, "median_slippage_proxy_v1"),
        slippage_exit=_component(SLIPPAGE_BASE_BPS_PER_SIDE, EvidenceQuality.ESTIMATED, "median_slippage_proxy_v1"),
        maker_adverse_entry=_component(0.0, EvidenceQuality.DECLARED, "taker_only_assumption"),
        maker_adverse_exit=_component(0.0, EvidenceQuality.DECLARED, "taker_only_assumption"),
        funding_cashflow_bps=base_funding_bps,
        funding_source_ref=FUNDING_SOURCE_REF,
    )
    stress_leg = ExecutionLegCost(
        leg_id=f"{campaign['symbol']}_stress",
        entry_role=LiquidityRole.TAKER,
        exit_role=LiquidityRole.TAKER,
        commission_entry=_component(COMMISSION_BPS_PER_SIDE, EvidenceQuality.DECLARED, "binance_usdm_taker_fee_tier"),
        commission_exit=_component(COMMISSION_BPS_PER_SIDE, EvidenceQuality.DECLARED, "binance_usdm_taker_fee_tier"),
        spread_entry=_component(SPREAD_STRESS_BPS_PER_SIDE, EvidenceQuality.ESTIMATED, "p95_spread_proxy_v1"),
        spread_exit=_component(SPREAD_STRESS_BPS_PER_SIDE, EvidenceQuality.ESTIMATED, "p95_spread_proxy_v1"),
        slippage_entry=_component(SLIPPAGE_STRESS_BPS_PER_SIDE, EvidenceQuality.ESTIMATED, "p95_slippage_proxy_v1"),
        slippage_exit=_component(SLIPPAGE_STRESS_BPS_PER_SIDE, EvidenceQuality.ESTIMATED, "p95_slippage_proxy_v1"),
        maker_adverse_entry=_component(0.0, EvidenceQuality.DECLARED, "taker_only_assumption"),
        maker_adverse_exit=_component(0.0, EvidenceQuality.DECLARED, "taker_only_assumption"),
        funding_cashflow_bps=stress_funding_bps,
        funding_source_ref=FUNDING_SOURCE_REF,
    )
    base_result = apply_costs(gross_bps, [base_leg])
    stress_result = apply_costs(gross_bps, [stress_leg])

    return {
        "gross_bps": gross_bps,
        "cost_model_v2_base": {
            "friction_bps": base_result.friction_bps,
            "funding_cashflow_bps": base_result.funding_cashflow_bps,
            "net_bps": base_result.net_bps,
            "evidence_quality": base_result.evidence_quality.value,
        },
        "cost_model_v2_stress": {
            "friction_bps": stress_result.friction_bps,
            "funding_cashflow_bps": stress_result.funding_cashflow_bps,
            "net_bps": stress_result.net_bps,
            "evidence_quality": stress_result.evidence_quality.value,
        },
        "legacy_26bp_round_trip_net_bps": gross_bps - LEGACY_BASE_ROUND_TRIP_BPS,
        "legacy_39bp_round_trip_net_bps": gross_bps - LEGACY_STRESS_ROUND_TRIP_BPS,
        "break_even_round_trip_bps": gross_bps,
    }


def summarize_cost_views(campaigns_with_costs: list[dict[str, Any]]) -> dict[str, Any]:
    if not campaigns_with_costs:
        return {"campaign_count": 0}
    frame = pd.DataFrame([c["cost_views"] for c in campaigns_with_costs])
    base_net = frame["cost_model_v2_base"].apply(lambda item: item["net_bps"])
    stress_net = frame["cost_model_v2_stress"].apply(lambda item: item["net_bps"])
    return {
        "campaign_count": len(frame),
        "mean_gross_bps": float(frame["gross_bps"].mean()),
        "mean_cost_model_v2_base_net_bps": float(base_net.mean()),
        "mean_cost_model_v2_stress_net_bps": float(stress_net.mean()),
        "mean_legacy_26bp_net_bps": float(frame["legacy_26bp_round_trip_net_bps"].mean()),
        "mean_legacy_39bp_net_bps": float(frame["legacy_39bp_round_trip_net_bps"].mean()),
        "mean_break_even_round_trip_bps": float(frame["break_even_round_trip_bps"].mean()),
        "hit_rate_cost_model_v2_base": float((base_net > 0).mean()),
    }

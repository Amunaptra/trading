from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .feature_engine import align_completed_4h, build_feature_snapshot
from .models import ExpertSignal, canonical_sha256


HYPOTHESIS_ID = "HYP-TREND-TSMOM-0001-V0"
EXPERT_ID = "trend_tsmom_v0"
EXPERT_VERSION = "1.0.0"


@dataclass(frozen=True)
class EligibilityContext:
    liquidity_eligible: bool
    symbol_flat: bool
    cooldown_complete: bool
    cost_gate_pass: bool
    portfolio_gate_pass: bool
    modeled_round_trip_cost_bps: float
    stressed_round_trip_cost_bps: float
    max_acceptable_execution_cost_bps: float


@dataclass(frozen=True)
class TrendDecision:
    eligible: bool
    reason_codes: tuple[str, ...]
    signal: ExpertSignal | None


def _context_multiplier(side: str, score_4h: float) -> float:
    signed = score_4h if side == "LONG" else -score_4h
    if signed >= 0.25:
        return 1.0
    if signed <= -0.25:
        return 0.5
    return 0.75


def evaluate_trend_v0(
    symbol: str,
    one_hour_features: pd.DataFrame,
    four_hour_features: pd.DataFrame,
    context: EligibilityContext,
    *,
    computed_at: int,
    threshold: float = 0.40,
    atr_multiple: float = 2.5,
) -> TrendDecision:
    """Evaluate the last closed 1h bar.  No quantity or order mechanics exist here."""
    aligned = align_completed_4h(one_hour_features, four_hour_features)
    if aligned.empty:
        return TrendDecision(False, ("NO_CLOSED_1H_BAR",), None)
    row = aligned.iloc[-1]
    reasons: list[str] = []
    required = ("trend.score", "vol.atr.14", "core.valid", "4h.trend.score", "4h.core.valid")
    if any(pd.isna(row.get(name)) for name in required) or not bool(row.get("core.valid")) or not bool(row.get("4h.core.valid")):
        reasons.append("CORE_FEATURE_UNAVAILABLE")
    if bool(row.get("shock.state", False)):
        reasons.append("SHOCK_STATE")
    if not context.liquidity_eligible:
        reasons.append("LIQUIDITY_INELIGIBLE")
    if not context.symbol_flat:
        reasons.append("SYMBOL_NOT_FLAT")
    if not context.cooldown_complete:
        reasons.append("COOLDOWN_ACTIVE")
    if not context.cost_gate_pass:
        reasons.append("COST_GATE_FAIL")
    if not context.portfolio_gate_pass:
        reasons.append("PORTFOLIO_GATE_FAIL")
    if reasons:
        return TrendDecision(False, tuple(reasons), None)

    score_1h = float(row["trend.score"])
    if score_1h >= threshold:
        side = "LONG"
    elif score_1h <= -threshold:
        side = "SHORT"
    else:
        return TrendDecision(False, ("BELOW_ENTRY_THRESHOLD",), None)

    score_4h = float(row["4h.trend.score"])
    multiplier = _context_multiplier(side, score_4h)
    atr = float(row["vol.atr.14"])
    entry_reference = float(row["close"])
    invalidation = entry_reference - atr_multiple * atr if side == "LONG" else entry_reference + atr_multiple * atr
    stop_distance_bps = abs(entry_reference - invalidation) / entry_reference * 10_000.0
    cost_r = context.modeled_round_trip_cost_bps / stop_distance_bps if stop_distance_bps > 0 else float("inf")

    snapshot = build_feature_snapshot(
        symbol,
        "1h",
        row,
        ("trend.score", "vol.atr.14", "shock.state"),
        computed_at=computed_at,
    )
    snapshot_hash = canonical_sha256(snapshot.to_dict())
    decision_time = int(row["close_time"])
    signal_payload = {
        "hypothesis_id": HYPOTHESIS_ID,
        "expert_id": EXPERT_ID,
        "symbol": symbol,
        "decision_time": decision_time,
        "side": side,
        "snapshot_hash": snapshot_hash,
    }
    signal = ExpertSignal(
        schema_version="ExpertSignalV1",
        signal_id=f"sig_{canonical_sha256(signal_payload)[:24]}",
        hypothesis_id=HYPOTHESIS_ID,
        expert_id=EXPERT_ID,
        expert_version=EXPERT_VERSION,
        symbol=symbol,
        decision_time=decision_time,
        source_1h_close=decision_time,
        source_4h_close=int(row["source_4h_close"]),
        feature_snapshot_id=snapshot.snapshot_id,
        feature_snapshot_hash=snapshot_hash,
        action_candidate="OPEN",
        position_side=side,
        score_1h=score_1h,
        score_4h=score_4h,
        threshold=float(threshold),
        context_multiplier=multiplier,
        atr=atr,
        proposed_invalidation=invalidation,
        requested_risk_fraction=0.0025 * multiplier,
        max_acceptable_execution_cost_bps=context.max_acceptable_execution_cost_bps,
        urgency_class="NEXT_EXECUTABLE_DECISION_POINT",
        cost_base_bps=context.modeled_round_trip_cost_bps,
        cost_stress_bps=context.stressed_round_trip_cost_bps,
        cost_r=cost_r,
        liquidity_eligible=context.liquidity_eligible,
        shock_state=False,
        cooldown_complete=context.cooldown_complete,
        expires_at=decision_time + 300_000,
        reason_codes=("TREND_THRESHOLD_PASS", f"CONTEXT_{multiplier:.2f}"),
    )
    return TrendDecision(True, signal.reason_codes, signal)

"""Identity- and chronology-safe successor setup materializer."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any


MATERIALIZER_VERSION = "CPCSuccessorMaterializerV1.0.0"


class MaterializationError(ValueError):
    pass


def _same_identity(rows: list[Mapping[str, Any]]) -> tuple[str, str]:
    symbols = {str(row.get("symbol") or "").upper() for row in rows}
    sides = {str(row.get("side") or "").lower() for row in rows}
    if len(symbols) != 1 or "" in symbols:
        raise MaterializationError("symbol_identity_mismatch")
    if len(sides) != 1 or not sides.issubset({"long", "short"}):
        raise MaterializationError("side_identity_mismatch")
    return next(iter(symbols)), next(iter(sides))


def materialize_setup_snapshot(
    *,
    structure: Mapping[str, Any],
    timing: Mapping[str, Any],
    liquidity_cost: Mapping[str, Any],
    max_timing_market_skew_ms: int = 5_000,
) -> dict[str, Any]:
    """Join complete evidence without inferring or backfilling missing facts."""
    try:
        if not all(isinstance(row, Mapping) for row in (structure, timing, liquidity_cost)):
            raise MaterializationError("evidence_object_missing")
        if structure.get("schema_version") != "CPCSuccessorCausalStructureV1":
            raise MaterializationError("structure_schema_invalid")
        if timing.get("schema_version") != "CPCSuccessorTimingEvidenceV1":
            raise MaterializationError("timing_schema_invalid")
        if liquidity_cost.get("schema_version") != "CPCSuccessorLiquidityCostEvidenceV1":
            raise MaterializationError("liquidity_cost_schema_invalid")
        if structure.get("status") != "EVIDENCE_READY":
            raise MaterializationError("structure_not_ready")
        if timing.get("status") not in {"FRESH_NO_CLOSED_5M", "CLOSED_5M_EVIDENCE"}:
            raise MaterializationError("timing_not_ready")
        if liquidity_cost.get("status") == "UNAVAILABLE" or not liquidity_cost.get("evidence_id"):
            raise MaterializationError("liquidity_cost_not_ready")
        if any(
            row.get("runtime_authority") != "NONE" or row.get("execution_authority") != "NONE"
            for row in (structure, timing, liquidity_cost)
        ):
            raise MaterializationError("upstream_authority_invalid")
        symbol, side = _same_identity([structure, timing, liquidity_cost])
        decision_times = {int(structure.get("decision_time") or 0), int(timing.get("decision_time") or 0)}
        if len(decision_times) != 1 or 0 in decision_times:
            raise MaterializationError("decision_time_mismatch")
        decision_time = next(iter(decision_times))
        timing_asof = int(timing.get("as_of_ms") or 0)
        market_asof = int(liquidity_cost.get("as_of_ms") or 0)
        if timing_asof < decision_time or market_asof < decision_time:
            raise MaterializationError("evidence_precedes_decision")
        skew_limit = int(max_timing_market_skew_ms)
        if skew_limit < 0:
            raise MaterializationError("timing_market_skew_limit_invalid")
        if abs(market_asof - timing_asof) > skew_limit:
            raise MaterializationError("timing_market_asof_skew_exceeded")
        movement = structure.get("movement")
        momentum = structure.get("momentum")
        regime = structure.get("regime")
        liquidity_context = structure.get("liquidity_context")
        if not all(isinstance(row, Mapping) for row in (movement, momentum, regime, liquidity_context)):
            raise MaterializationError("structure_block_missing")
        remaining = movement.get("remaining_target_space_r")
        if remaining is None:
            raise MaterializationError("remaining_target_space_unavailable")
        snapshot = {
            "schema_version": "CPCSuccessorSetupSnapshotV1",
            "materializer_version": MATERIALIZER_VERSION,
            "symbol": symbol,
            "side": side,
            "decision_time": decision_time,
            "evidence_frozen_at_ms": max(timing_asof, market_asof),
            "source_close_time": int(structure.get("source_1h_close") or 0),
            "closed_bar_only": structure.get("closed_bar_only") is True,
            "regime": {
                "state": regime.get("state"),
                "direction": regime.get("direction"),
                "confidence": regime.get("confidence"),
            },
            "movement": {
                "impulse_age_bars": movement.get("impulse_age_bars"),
                "pre_entry_extension_r": movement.get("pre_entry_extension_r"),
                "remaining_target_space_r": remaining,
                "risk_distance": movement.get("risk_distance"),
                "retracement_depth_r": timing.get("retracement_depth_r"),
                "recovery_quality": timing.get("recovery_quality"),
                "recovery_proven": timing.get("recovery_proven"),
            },
            "momentum": {
                "directional_acceleration": momentum.get("directional_acceleration"),
                "decay_ratio": momentum.get("decay_ratio"),
                "divergence": momentum.get("divergence"),
            },
            "liquidity": {
                "quote_volume_24h": liquidity_context.get("quote_volume_24h"),
                "bbo_spread_bps": liquidity_cost.get("bbo_spread_bps"),
                "executable_depth_10bps_usdt": liquidity_cost.get("executable_depth_10bps_usdt"),
            },
            "economics": {
                "entry_vwap": liquidity_cost.get("entry_vwap"),
                "gross_target_r": liquidity_cost.get("gross_target_r"),
                "round_trip_cost_r": liquidity_cost.get("estimated_cost_r"),
                "net_target_r": liquidity_cost.get("cost_adjusted_target_r"),
            },
            "evidence_refs": {
                "structure_builder_version": structure.get("builder_version"),
                "timing_version": timing.get("timing_version"),
                "liquidity_cost_evidence_id": liquidity_cost.get("evidence_id"),
            },
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
            "eligible_for_execution": False,
        }
        if 'measurement_cohort' in structure:
            cohort = structure['measurement_cohort']
            reasons = structure.get('selection_rejection_reasons')
            if cohort not in {'STRICT_ELIGIBLE', 'REJECTED_CONTROL'} or not isinstance(reasons, list):
                raise MaterializationError('measurement_cohort_invalid')
            if (cohort == 'REJECTED_CONTROL') != bool(reasons):
                raise MaterializationError('measurement_rejection_identity_invalid')
            snapshot['measurement_cohort'] = cohort
            snapshot['selection_rejection_reasons'] = list(reasons)
        encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        snapshot["snapshot_id"] = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        return {
            "schema_version": "CPCSuccessorSetupMaterializationV1",
            "status": "MATERIALIZED",
            "snapshot": snapshot,
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
            "eligible_for_execution": False,
        }
    except (MaterializationError, TypeError, ValueError, KeyError) as exc:
        return {
            "schema_version": "CPCSuccessorSetupMaterializationV1",
            "status": "UNAVAILABLE",
            "reason_codes": [str(exc)],
            "snapshot": None,
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
            "eligible_for_execution": False,
        }

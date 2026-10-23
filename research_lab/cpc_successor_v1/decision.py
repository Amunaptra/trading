"""Pure, causal decision contract for the CPC V7 successor.

The evaluator answers one narrow question: is a fully observed setup early
enough, aligned with its market regime, liquid enough and left with enough
structural room to justify bounded replay?  It cannot create a V4 intent.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any


DECISION_VERSION = "CPCSuccessorDecisionV1.0.0"
INPUT_SCHEMA = "CPCSuccessorSetupSnapshotV1"
POLICY_SCHEMA = "CPCSuccessorMeasurementPolicyV1"


class ContractError(ValueError):
    """The input is not causally assessable under the frozen contract."""


def _finite_number(value: Any, name: str, *, minimum: float | None = None) -> float:
    if isinstance(value, bool):
        raise ContractError(f"{name}_invalid")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ContractError(f"{name}_missing") from exc
    if not math.isfinite(number):
        raise ContractError(f"{name}_invalid")
    if minimum is not None and number < minimum:
        raise ContractError(f"{name}_below_minimum")
    return number


def _integer(value: Any, name: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool):
        raise ContractError(f"{name}_invalid")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ContractError(f"{name}_missing") from exc
    if number < minimum:
        raise ContractError(f"{name}_below_minimum")
    return number


def _mapping(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ContractError(f"{name}_missing")
    return value


def _canonical_hash(value: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        value, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _load_policy(policy: Mapping[str, Any]) -> dict[str, float | int]:
    if policy.get("schema_version") != POLICY_SCHEMA:
        raise ContractError("policy_schema_invalid")
    if policy.get("mode") != "BOUNDED_REPLAY_ONLY":
        raise ContractError("policy_authority_invalid")
    thresholds = _mapping(policy.get("thresholds"), "thresholds")
    parsed: dict[str, float | int] = {
        "min_regime_confidence": _finite_number(
            thresholds.get("min_regime_confidence"), "min_regime_confidence", minimum=0
        ),
        "max_fresh_impulse_age_bars": _integer(
            thresholds.get("max_fresh_impulse_age_bars"), "max_fresh_impulse_age_bars", minimum=1
        ),
        "max_fresh_extension_r": _finite_number(
            thresholds.get("max_fresh_extension_r"), "max_fresh_extension_r", minimum=0
        ),
        "max_entry_extension_r": _finite_number(
            thresholds.get("max_entry_extension_r"), "max_entry_extension_r", minimum=0
        ),
        "min_remaining_target_space_r": _finite_number(
            thresholds.get("min_remaining_target_space_r"), "min_remaining_target_space_r", minimum=0
        ),
        "min_retracement_depth_r": _finite_number(
            thresholds.get("min_retracement_depth_r"), "min_retracement_depth_r", minimum=0
        ),
        "min_recovery_quality": _finite_number(
            thresholds.get("min_recovery_quality"), "min_recovery_quality", minimum=0
        ),
        "max_bbo_spread_bps": _finite_number(
            thresholds.get("max_bbo_spread_bps"), "max_bbo_spread_bps", minimum=0
        ),
        "min_quote_volume_24h": _finite_number(
            thresholds.get("min_quote_volume_24h"), "min_quote_volume_24h", minimum=0
        ),
        "max_cost_r": _finite_number(thresholds.get("max_cost_r"), "max_cost_r", minimum=0),
        "min_net_target_r": _finite_number(
            thresholds.get("min_net_target_r"), "min_net_target_r", minimum=0
        ),
    }
    if parsed["max_fresh_extension_r"] > parsed["max_entry_extension_r"]:
        raise ContractError("extension_threshold_order_invalid")
    if not 0 <= parsed["min_regime_confidence"] <= 1:
        raise ContractError("min_regime_confidence_invalid")
    if not 0 <= parsed["min_recovery_quality"] <= 1:
        raise ContractError("min_recovery_quality_invalid")
    return parsed


def _unavailable(snapshot: Any, reason: str) -> dict[str, Any]:
    symbol = snapshot.get("symbol") if isinstance(snapshot, Mapping) else None
    return {
        "schema_version": "CPCSuccessorDecisionV1",
        "decision_version": DECISION_VERSION,
        "status": "UNAVAILABLE",
        "symbol": symbol,
        "side": snapshot.get("side") if isinstance(snapshot, Mapping) else None,
        "timing_state": "UNAVAILABLE",
        "eligible_for_execution": False,
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "reason_codes": [reason],
        "assessment": None,
    }


def evaluate_setup(snapshot: Mapping[str, Any], policy: Mapping[str, Any]) -> dict[str, Any]:
    """Evaluate one closed-bar snapshot without IO or execution authority.

    The snapshot must already be frozen at ``decision_time``.  All nested
    blocks are mandatory so that missing regime, age, room, liquidity or cost
    evidence is never silently normalized into a pass.
    """
    try:
        if not isinstance(snapshot, Mapping) or snapshot.get("schema_version") != INPUT_SCHEMA:
            raise ContractError("snapshot_schema_invalid")
        thresholds = _load_policy(policy)
        symbol = str(snapshot.get("symbol") or "").strip().upper()
        if not symbol.endswith("USDT"):
            raise ContractError("symbol_invalid")
        side = str(snapshot.get("side") or "").lower()
        if side not in {"long", "short"}:
            raise ContractError("side_invalid")
        decision_time = _integer(snapshot.get("decision_time"), "decision_time", minimum=1)
        source_close_time = _integer(
            snapshot.get("source_close_time"), "source_close_time", minimum=1
        )
        if source_close_time > decision_time:
            raise ContractError("future_bar_leakage")
        if snapshot.get("closed_bar_only") is not True:
            raise ContractError("closed_bar_contract_not_proven")

        regime = _mapping(snapshot.get("regime"), "regime")
        movement = _mapping(snapshot.get("movement"), "movement")
        momentum = _mapping(snapshot.get("momentum"), "momentum")
        liquidity = _mapping(snapshot.get("liquidity"), "liquidity")
        economics = _mapping(snapshot.get("economics"), "economics")

        regime_state = str(regime.get("state") or "").upper()
        regime_direction = str(regime.get("direction") or "").upper()
        regime_confidence = _finite_number(regime.get("confidence"), "regime_confidence", minimum=0)
        if regime_confidence > 1:
            raise ContractError("regime_confidence_invalid")
        expected_direction = "UP" if side == "long" else "DOWN"

        impulse_age = _integer(movement.get("impulse_age_bars"), "impulse_age_bars")
        extension_r = _finite_number(movement.get("pre_entry_extension_r"), "pre_entry_extension_r", minimum=0)
        remaining_r = _finite_number(
            movement.get("remaining_target_space_r"), "remaining_target_space_r", minimum=0
        )
        retracement_r = _finite_number(
            movement.get("retracement_depth_r"), "retracement_depth_r", minimum=0
        )
        recovery_quality = _finite_number(
            movement.get("recovery_quality"), "recovery_quality", minimum=0
        )
        if recovery_quality > 1:
            raise ContractError("recovery_quality_invalid")

        acceleration = _finite_number(
            momentum.get("directional_acceleration"), "directional_acceleration"
        )
        decay_ratio = _finite_number(momentum.get("decay_ratio"), "decay_ratio", minimum=0)
        divergence = str(momentum.get("divergence") or "").upper()
        if divergence not in {"NONE", "BULLISH", "BEARISH"}:
            raise ContractError("divergence_invalid")

        quote_volume = _finite_number(
            liquidity.get("quote_volume_24h"), "quote_volume_24h", minimum=0
        )
        spread_bps = _finite_number(liquidity.get("bbo_spread_bps"), "bbo_spread_bps", minimum=0)
        depth_10bps = _finite_number(
            liquidity.get("executable_depth_10bps_usdt"), "executable_depth_10bps_usdt", minimum=0
        )

        gross_target_r = _finite_number(economics.get("gross_target_r"), "gross_target_r", minimum=0)
        cost_r = _finite_number(economics.get("round_trip_cost_r"), "round_trip_cost_r", minimum=0)
        net_target_r = gross_target_r - cost_r

        fresh = (
            impulse_age <= thresholds["max_fresh_impulse_age_bars"]
            and extension_r <= thresholds["max_fresh_extension_r"]
        )
        timing_state = "FRESH" if fresh else (
            "DEVELOPING" if extension_r <= thresholds["max_entry_extension_r"] else "EXTENDED"
        )

        reasons: list[str] = []
        wait_reasons: list[str] = []
        if regime_state not in {"TRENDING", "TRANSITION"}:
            reasons.append("regime_not_directional")
        if regime_direction != expected_direction:
            reasons.append("regime_direction_mismatch")
        if regime_confidence < thresholds["min_regime_confidence"]:
            reasons.append("regime_confidence_below_floor")
        if remaining_r < thresholds["min_remaining_target_space_r"]:
            reasons.append("insufficient_remaining_target_space")
        if quote_volume < thresholds["min_quote_volume_24h"]:
            reasons.append("quote_volume_below_floor")
        if spread_bps > thresholds["max_bbo_spread_bps"]:
            reasons.append("spread_above_ceiling")
        if depth_10bps <= 0:
            reasons.append("executable_depth_unavailable")
        if cost_r > thresholds["max_cost_r"]:
            reasons.append("cost_r_above_ceiling")
        if net_target_r < thresholds["min_net_target_r"]:
            reasons.append("net_target_below_floor")
        adverse_divergence = "BEARISH" if side == "long" else "BULLISH"
        if divergence == adverse_divergence:
            wait_reasons.append("adverse_momentum_divergence")
        if acceleration < 0 or decay_ratio < 1:
            wait_reasons.append("directional_momentum_decelerating")
        if timing_state == "EXTENDED":
            wait_reasons.append("entry_extension_above_ceiling")
        if not fresh and (
            retracement_r < thresholds["min_retracement_depth_r"]
            or recovery_quality < thresholds["min_recovery_quality"]
        ):
            wait_reasons.append("retrace_recovery_not_proven")

        if reasons:
            status = "REJECTED"
            reason_codes = sorted(set(reasons + wait_reasons))
        elif wait_reasons:
            status = "WAIT_RETRACE"
            reason_codes = sorted(set(wait_reasons))
        else:
            status = "READY_FOR_BOUNDED_REPLAY"
            reason_codes = ["all_successor_contract_dimensions_passed"]

        assessment = {
            "regime": {
                "state": regime_state,
                "direction": regime_direction,
                "confidence": regime_confidence,
            },
            "movement": {
                "impulse_age_bars": impulse_age,
                "pre_entry_extension_r": extension_r,
                "remaining_target_space_r": remaining_r,
                "retracement_depth_r": retracement_r,
                "recovery_quality": recovery_quality,
            },
            "momentum": {
                "directional_acceleration": acceleration,
                "decay_ratio": decay_ratio,
                "divergence": divergence,
            },
            "liquidity": {
                "quote_volume_24h": quote_volume,
                "bbo_spread_bps": spread_bps,
                "executable_depth_10bps_usdt": depth_10bps,
            },
            "economics": {
                "gross_target_r": gross_target_r,
                "round_trip_cost_r": cost_r,
                "net_target_r": net_target_r,
            },
        }
        identity = {
            "decision_version": DECISION_VERSION,
            "policy_id": policy.get("policy_id"),
            "symbol": symbol,
            "side": side,
            "decision_time": decision_time,
            "source_close_time": source_close_time,
            "timing_state": timing_state,
            "assessment": assessment,
        }
        return {
            "schema_version": "CPCSuccessorDecisionV1",
            "decision_version": DECISION_VERSION,
            "decision_id": f"cpcs_{_canonical_hash(identity)[:24]}",
            "policy_id": policy.get("policy_id"),
            "status": status,
            "symbol": symbol,
            "side": side,
            "decision_time": decision_time,
            "source_close_time": source_close_time,
            "timing_state": timing_state,
            "eligible_for_execution": False,
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
            "reason_codes": reason_codes,
            "assessment": assessment,
        }
    except ContractError as exc:
        return _unavailable(snapshot, str(exc))

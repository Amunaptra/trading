"""Receipt-aware bridge from the shared Public store to causal structure.

The shared cache can contain multiple observations for one Binance close while
the official candle settles.  This bridge reuses the existing CPC canonical
settlement contract; it never chooses a duplicate by file or query order.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from research_lab.alpha_program_v1.cpc_feature_snapshot import _bars

from .causal_structure import HOUR_MS, MINIMUM_1H_BARS, build_causal_structure


BRIDGE_VERSION = "CPCSuccessorPublicSourceBridgeV1.0.0"


def build_structure_from_public_observations(
    *,
    symbol: str,
    side: str,
    decision_time: int,
    as_of_ms: int,
    observations: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Canonicalize visible receipts, then build the successor structure row."""
    try:
        canonical, conflicts = _bars(observations, symbol, int(decision_time), int(as_of_ms))
        window_start = int(decision_time) - (MINIMUM_1H_BARS - 1) * HOUR_MS
        relevant_conflicts = [event for event in conflicts if window_start <= event <= decision_time]
        if relevant_conflicts:
            raise ValueError("conflicting_receipt_in_required_window")
        required = canonical[-MINIMUM_1H_BARS:]
        if len(required) < MINIMUM_1H_BARS:
            raise ValueError("insufficient_canonical_1h_history")
        result = build_causal_structure(
            symbol=symbol,
            side=side,
            decision_time=decision_time,
            closed_1h_bars=required,
        )
        result["source_bridge"] = {
            "bridge_version": BRIDGE_VERSION,
            "raw_observation_count": len(observations),
            "canonical_bar_count": len(canonical),
            "required_bar_count": len(required),
            "conflict_count": len(conflicts),
            "as_of_ms": int(as_of_ms),
            "canonicalizer": "CPCFeatureSnapshotV1._bars",
        }
        return result
    except (ValueError, TypeError, KeyError) as exc:
        return {
            "schema_version": "CPCSuccessorCausalStructureV1",
            "builder_version": "CPCSuccessorCausalStructureV1.0.0",
            "symbol": str(symbol).strip().upper(),
            "side": str(side).strip().lower(),
            "decision_time": decision_time,
            "status": "UNAVAILABLE",
            "quality_codes": [str(exc)],
            "closed_bar_only": False,
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
            "source_bridge": {
                "bridge_version": BRIDGE_VERSION,
                "raw_observation_count": len(observations),
                "as_of_ms": as_of_ms,
            },
        }

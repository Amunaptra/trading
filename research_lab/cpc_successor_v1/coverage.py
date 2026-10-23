"""Coverage audit for bridging the current CPC snapshot into the successor.

This module measures availability only. It never fabricates successor fields
from semantically different V7 features.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any


COVERAGE_SCHEMA = "CPCSuccessorInputCoverageAuditV1"

DIRECT_FIELDS = {
    "movement.impulse_age_bars.long": "trend_age_up",
    "movement.impulse_age_bars.short": "trend_age_down",
    "momentum.directional_acceleration.long": "momentum_acceleration_1h_vs_prior3",
    "momentum.directional_acceleration.short": "momentum_acceleration_1h_vs_prior3",
    "liquidity.quote_volume_24h_proxy": "liquidity_median_daily_quote_30d",
}

REQUIRED_NEW_FIELDS = (
    "regime.state",
    "regime.direction",
    "regime.confidence",
    "movement.pre_entry_extension_r",
    "movement.remaining_target_space_r",
    "movement.retracement_depth_r",
    "movement.recovery_quality",
    "momentum.decay_ratio",
    "momentum.divergence",
    "liquidity.bbo_spread_bps",
    "liquidity.executable_depth_10bps_usdt",
    "economics.gross_target_r",
    "economics.round_trip_cost_r",
)


def _present(value: Any) -> bool:
    if value is None or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return isinstance(value, str) and bool(value.strip())


def audit_current_snapshot(payload: Mapping[str, Any]) -> dict[str, Any]:
    rows = payload.get("rows")
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        raise ValueError("rows_missing")
    valid_rows = [row for row in rows if isinstance(row, Mapping) and row.get("quality") == "VALID"]
    direct: dict[str, Any] = {}
    for contract_field, source_field in DIRECT_FIELDS.items():
        available = sum(1 for row in valid_rows if _present(row.get(source_field)))
        direct[contract_field] = {
            "source_field": source_field,
            "available_rows": available,
            "valid_rows": len(valid_rows),
            "coverage": (available / len(valid_rows)) if valid_rows else 0.0,
            "semantic_status": "DIRECT_OR_DIRECTIONALLY_SIGNED",
        }
    return {
        "schema_version": COVERAGE_SCHEMA,
        "source_version": payload.get("version"),
        "snapshot_id": payload.get("snapshot_id"),
        "decision_time": payload.get("decision_time"),
        "universe_rows": len(rows),
        "valid_rows": len(valid_rows),
        "direct_field_coverage": direct,
        "required_new_fields": list(REQUIRED_NEW_FIELDS),
        "bridge_ready": False,
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "conclusion": (
            "Current CPC snapshot alone cannot satisfy the successor contract. "
            "A causal 1h/4h structure-regime builder, closed-5m timing evidence, "
            "contemporaneous BBO/depth and observed cost bridge are required."
        ),
    }


def audit_file(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, Mapping):
        raise ValueError("snapshot_not_object")
    return audit_current_snapshot(payload)

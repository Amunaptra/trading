from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Mapping


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True)
class FeatureValue:
    feature_id: str
    feature_version: str
    symbol: str
    owner_timeframe: str
    source_bar_close_time: int
    knowledge_time: int
    computed_at: int
    value: float | bool | None
    unit: str
    warmup_complete: bool
    stale: bool
    valid: bool
    quality_code: str
    provenance: str


@dataclass(frozen=True)
class FeatureSnapshot:
    schema_version: str
    snapshot_id: str
    symbol: str
    decision_time: int
    as_of_event_time: int
    watermark: int
    feature_registry_version: str
    valid: bool
    features: Mapping[str, FeatureValue]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExpertSignal:
    schema_version: str
    signal_id: str
    hypothesis_id: str
    expert_id: str
    expert_version: str
    symbol: str
    decision_time: int
    source_1h_close: int
    source_4h_close: int
    feature_snapshot_id: str
    feature_snapshot_hash: str
    action_candidate: str
    position_side: str
    score_1h: float
    score_4h: float
    threshold: float
    context_multiplier: float
    atr: float
    proposed_invalidation: float
    requested_risk_fraction: float
    max_acceptable_execution_cost_bps: float
    urgency_class: str
    cost_base_bps: float
    cost_stress_bps: float
    cost_r: float
    liquidity_eligible: bool
    shock_state: bool
    cooldown_complete: bool
    expires_at: int
    reason_codes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """The schema deliberately cannot express order mechanics or quantity."""
        return asdict(self)

"""Pure CPC Portfolio V2 allocation-plan boundary; no IO or exchange writes."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

from .cpc_portfolio_allocator import allocate_portfolio


VERSION = "CPCPortfolioAllocationPlanV1"


def build_allocation_plan(
    *, pool: Mapping[str, Any], correlations: Mapping[str, Any],
    active_positions: Sequence[Mapping[str, Any]], policy: Mapping[str, Any],
) -> dict[str, Any]:
    """Bind one candidate pool, correlation artifact and policy to a plan."""
    snapshot_id = pool.get("snapshot_id")
    if (pool.get("version") != "CPCDemoPortfolioDecisionV2"
            or pool.get("status") not in {"CANDIDATE_POOL", "NO_CANDIDATE"}
            or not isinstance(snapshot_id, str) or not snapshot_id
            or correlations.get("schema_version") != "CPCPortfolioCorrelationEvidenceV1"
            or correlations.get("snapshot_id") != snapshot_id
            or correlations.get("decision_time") != pool.get("decision_time")
            or policy.get("schema_version") != "CPCPortfolioRiskApprovalCardV2"):
        return {"schema_version": VERSION, "status": "REJECTED",
                "reason": "portfolio_lineage_or_policy_invalid", "allocation": None}
    candidates = pool.get("candidates")
    if not isinstance(candidates, (list, tuple)):
        return {"schema_version": VERSION, "status": "REJECTED",
                "reason": "candidate_pool_invalid", "allocation": None}
    ranked = []
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            return {"schema_version": VERSION, "status": "REJECTED",
                    "reason": "candidate_pool_invalid", "allocation": None}
        ranked.append({**candidate, "risk_usdt": policy.get("target_risk_usdt")})
    allocation = allocate_portfolio(
        candidates=ranked, active_positions=active_positions, policy=policy,
        correlations=correlations.get("pairs") or {})
    if allocation.get("status") != "ALLOCATED":
        return {"schema_version": VERSION, "status": "REJECTED",
                "reason": allocation.get("reason"), "allocation": allocation}
    body = {
        "schema_version": VERSION,
        "status": "ALLOCATION_READY",
        "executable": False,
        "snapshot_id": snapshot_id,
        "decision_time": pool.get("decision_time"),
        "correlation_evidence_id": correlations.get("evidence_id"),
        "approval_ref": policy.get("approval_ref"),
        "allocation": allocation,
    }
    body["allocation_plan_id"] = hashlib.sha256(json.dumps(
        body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    return body

"""Pure projection of durable CPC reservations/artifacts into guard claims."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


VERSION = "CPCPortfolioOwnershipProjectionV1"


def project_owned_positions(
    *, active_reservations: Sequence[Mapping[str, Any]],
    artifacts_by_candidate: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    claims: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for reservation in active_reservations:
        candidate_id = str(reservation.get("candidate_id") or "")
        reference = str(reservation.get("reference") or "")
        if reservation.get("state") != "OPEN":
            errors.append({"candidate_id": candidate_id,
                           "reason": "reservation_not_protected_open"})
            continue
        artifact = artifacts_by_candidate.get(candidate_id)
        if not isinstance(artifact, Mapping):
            errors.append({"candidate_id": candidate_id, "reason": "artifact_missing"})
            continue
        candidate = artifact.get("candidate")
        plan = artifact.get("execution_plan")
        protection = artifact.get("protection_plan")
        if (not isinstance(candidate, Mapping) or candidate.get("candidate_id") != candidate_id
                or not isinstance(plan, Mapping)
                or not isinstance(protection, Mapping)
                or protection.get("execution_id") != plan.get("execution_id")
                or protection.get("execution_plan_hash") != plan.get("plan_hash")):
            errors.append({"candidate_id": candidate_id,
                           "reason": "artifact_identity_or_protection_invalid"})
            continue
        stop = protection.get("stop_request")
        target = protection.get("target_request")
        if not isinstance(stop, Mapping) or not isinstance(target, Mapping):
            errors.append({"candidate_id": candidate_id,
                           "reason": "protection_requests_missing"})
            continue
        ids = [stop.get("newClientOrderId"), target.get("newClientOrderId")]
        symbol = str(plan.get("symbol") or "").upper()
        side = str(plan.get("side") or "").lower()
        if (not reference or not symbol or side not in {"long", "short"}
                or any(not isinstance(value, str) or not value for value in ids)):
            errors.append({"candidate_id": candidate_id,
                           "reason": "ownership_fields_invalid"})
            continue
        claims.append({"candidate_id": candidate_id, "symbol": symbol, "side": side,
                       "reservation_reference": reference,
                       "protection_client_ids": ids,
                       "risk_usdt": reservation.get("risk_usdt")})
    return {"schema_version": VERSION,
            "status": "READY" if not errors else "UNAVAILABLE",
            "claims": claims, "errors": errors}

"""CPC Portfolio V2 candidate-pool decision core.

V1 remains the frozen Top-1 parity reference.  V2 deliberately projects every
eligible, non-cooldown symbol from the same immutable hourly snapshot into a
ranked pool.  It performs no IO, reservation or exchange write.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from .cpc_demo_decision import COOLDOWN_MS, decide


VERSION = "CPCDemoPortfolioDecisionV2"


def _candidate_id(snapshot_id: str, decision_time: int, symbol: str) -> str:
    payload = json.dumps([VERSION, snapshot_id, decision_time, symbol], separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def decide_candidate_pool(
    snapshot: Mapping[str, Any], *, decision_time: int,
    last_selected: Mapping[str, int],
) -> dict[str, Any]:
    """Return every currently eligible candidate in deterministic score order."""
    base = decide(snapshot, decision_time=decision_time, last_selected={})
    result: dict[str, Any] = {
        "version": VERSION,
        "status": "UNAVAILABLE",
        "snapshot_id": snapshot.get("snapshot_id") if isinstance(snapshot, Mapping) else None,
        "decision_time": decision_time,
        "candidates": [],
        "diagnostics": [],
        "reasons": [],
    }
    if not isinstance(last_selected, Mapping) or any(
        not isinstance(symbol, str) or not symbol
        or type(selected_at) is not int or selected_at <= 0 or selected_at > decision_time
        for symbol, selected_at in last_selected.items()
    ):
        result["reasons"] = ["invalid_cooldown_state"]
        return result
    diagnostics = base.get("diagnostics")
    if not isinstance(diagnostics, list):
        result["reasons"] = list(base.get("reasons") or ["invalid_snapshot"])
        return result
    if not diagnostics and base.get("status") == "UNAVAILABLE":
        result["reasons"] = list(base.get("reasons") or ["invalid_snapshot"])
        return result
    rows = {
        row.get("symbol"): row for row in (snapshot.get("rows") or [])
        if isinstance(row, Mapping) and isinstance(row.get("symbol"), str)
    }
    snapshot_id = str(snapshot.get("snapshot_id") or "")
    candidates: list[dict[str, Any]] = []
    for item in diagnostics:
        diagnostic = dict(item)
        symbol = str(diagnostic.get("symbol") or "")
        # V1 rewrites its highest ranked ELIGIBLE diagnostic to SELECTED.
        # In V2 that row is still a pool member; dropping SELECTED here would
        # systematically discard the best candidate from every snapshot.
        if diagnostic.get("status") not in {"ELIGIBLE", "SELECTED"}:
            result["diagnostics"].append(diagnostic)
            continue
        selected_at = last_selected.get(symbol)
        if selected_at is not None and decision_time < selected_at + COOLDOWN_MS:
            diagnostic.update(status="COOLDOWN", reasons=["fixed_24h_overlap"])
            result["diagnostics"].append(diagnostic)
            continue
        row = rows.get(symbol)
        if not isinstance(row, Mapping) or not isinstance(row.get("atr14"), (int, float)) \
                or isinstance(row.get("atr14"), bool) or row["atr14"] <= 0:
            diagnostic.update(status="UNAVAILABLE", reasons=["risk_undefined"])
            result["diagnostics"].append(diagnostic)
            continue
        metrics = diagnostic.get("metrics") if isinstance(diagnostic.get("metrics"), Mapping) else {}
        candidate = {
            "decision_version": VERSION,
            "candidate_id": _candidate_id(snapshot_id, decision_time, symbol),
            "snapshot_id": snapshot_id,
            "decision_time": decision_time,
            "as_of_ms": snapshot.get("as_of_ms"),
            "symbol": symbol,
            "side": "long" if float(metrics["momentum_rank"]) > 0 else "short",
            "selector_score": float(metrics["selector_score"]),
            "rank_metrics": dict(metrics),
        }
        candidates.append(candidate)
        diagnostic.update(status="POOLED", reasons=[])
        result["diagnostics"].append(diagnostic)
    candidates.sort(key=lambda row: (-row["selector_score"], row["symbol"]))
    for index, candidate in enumerate(candidates, start=1):
        candidate["pool_rank"] = index
    result["candidates"] = candidates
    result["status"] = "CANDIDATE_POOL" if candidates else (
        "UNAVAILABLE" if any(row.get("status") == "UNAVAILABLE" for row in result["diagnostics"])
        else "NO_CANDIDATE"
    )
    result["reasons"] = [] if candidates else ["no_eligible_symbol"]
    result["counts"] = {
        "universe": len(result["diagnostics"]),
        "pooled": len(candidates),
        "cooldown": sum(row.get("status") == "COOLDOWN" for row in result["diagnostics"]),
        "unavailable": sum(row.get("status") == "UNAVAILABLE" for row in result["diagnostics"]),
    }
    return result

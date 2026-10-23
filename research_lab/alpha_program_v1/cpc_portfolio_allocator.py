"""Pure CPC Portfolio V2 risk, direction and correlation allocator."""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any


VERSION = "CPCPortfolioAllocatorV1"


def _d(value: Any, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field}_invalid") from None
    if isinstance(value, bool) or not result.is_finite() or result <= 0:
        raise ValueError(f"{field}_invalid")
    return result


def _pair_key(left: str, right: str) -> str:
    return "|".join(sorted((left, right)))


def _candidate_component(
    symbol: str, positions: Sequence[Mapping[str, Any]],
    correlations: Mapping[str, Any], threshold: float,
) -> tuple[list[dict[str, Any]], str | None]:
    """Return the candidate's transitive absolute-correlation component.

    A-B and B-C above the threshold place A, B and C in one cluster even when
    A-C itself is below the threshold.  A complete pair matrix is required for
    the proposed portfolio; missing evidence is never interpreted as zero.
    """
    nodes = [dict(row) for row in positions]
    candidate_node = {"symbol": symbol}
    nodes.append(candidate_node)
    adjacency = {str(row.get("symbol") or "").upper(): set() for row in nodes}
    for index, left in enumerate(nodes):
        left_symbol = str(left.get("symbol") or "").upper()
        for right in nodes[index + 1:]:
            right_symbol = str(right.get("symbol") or "").upper()
            key = _pair_key(left_symbol, right_symbol)
            if key not in correlations:
                return [], "correlation_evidence_missing"
            try:
                value = float(correlations[key])
            except (TypeError, ValueError):
                return [], "correlation_evidence_invalid"
            if not math.isfinite(value) or abs(value) > 1:
                return [], "correlation_evidence_invalid"
            if abs(value) >= threshold:
                adjacency[left_symbol].add(right_symbol)
                adjacency[right_symbol].add(left_symbol)
    connected = {symbol}
    pending = [symbol]
    while pending:
        current = pending.pop()
        for neighbour in adjacency[current] - connected:
            connected.add(neighbour)
            pending.append(neighbour)
    return [row for row in positions
            if str(row.get("symbol") or "").upper() in connected], None


def allocate_portfolio(
    *, candidates: Sequence[Mapping[str, Any]],
    active_positions: Sequence[Mapping[str, Any]], policy: Mapping[str, Any],
    correlations: Mapping[str, Any],
) -> dict[str, Any]:
    """Allocate ranked candidates without mutating caller state.

    Missing pair-correlation evidence fails only the affected additional
    candidate; it is never silently converted to zero correlation.
    """
    try:
        max_positions = int(policy["max_positions"])
        max_cluster_positions = int(policy["max_correlation_cluster_positions"])
        if isinstance(policy["max_positions"], bool) or max_positions <= 0:
            raise ValueError("max_positions_invalid")
        if (isinstance(policy["max_correlation_cluster_positions"], bool)
                or max_cluster_positions <= 0):
            raise ValueError("max_correlation_cluster_positions_invalid")
        aggregate_cap = _d(policy["total_risk_usdt"], "total_risk_usdt")
        direction_cap = _d(policy["max_direction_risk_usdt"], "max_direction_risk_usdt")
        cluster_cap = _d(policy["max_correlation_cluster_risk_usdt"],
                         "max_correlation_cluster_risk_usdt")
        threshold = float(policy["correlation_threshold_abs"])
        if not math.isfinite(threshold) or not 0 < threshold <= 1:
            raise ValueError("correlation_threshold_abs_invalid")
    except (KeyError, TypeError, ValueError) as exc:
        return {"version": VERSION, "status": "REJECTED", "reason": str(exc),
                "accepted": [], "rejected": []}

    positions = [dict(row) for row in active_positions]
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    active_symbols = [str(row.get("symbol") or "").upper() for row in positions]
    try:
        active_valid = all(
            symbol and str(row.get("side") or "").lower() in {"long", "short"}
            and _d(row.get("risk_usdt"), "risk_usdt") > 0
            for symbol, row in zip(active_symbols, positions))
    except ValueError:
        active_valid = False
    if not active_valid or len(set(active_symbols)) != len(active_symbols):
        return {"version": VERSION, "status": "REJECTED",
                "reason": "active_portfolio_invalid", "accepted": [], "rejected": []}
    seen = set(active_symbols)

    def risk(rows: Sequence[Mapping[str, Any]]) -> Decimal:
        return sum((_d(row.get("risk_usdt"), "risk_usdt") for row in rows), Decimal(0))

    for raw in candidates:
        candidate = dict(raw)
        symbol = str(candidate.get("symbol") or "").upper()
        side = str(candidate.get("side") or "").lower()
        try:
            requested = _d(candidate.get("risk_usdt"), "candidate_risk_usdt")
        except ValueError as exc:
            rejected.append({**candidate, "allocation_reason": str(exc)})
            continue
        reason = None
        if not symbol or side not in {"long", "short"}:
            reason = "candidate_identity_invalid"
        elif symbol in seen:
            reason = "symbol_already_exposed"
        elif len(positions) >= max_positions:
            reason = "max_positions_exceeded"
        elif risk(positions) + requested > aggregate_cap:
            reason = "total_risk_usdt_exceeded"
        elif risk([row for row in positions if str(row.get("side") or "").lower() == side]) + requested > direction_cap:
            reason = "direction_risk_usdt_exceeded"
        correlated: list[dict[str, Any]] = []
        if reason is None:
            correlated, reason = _candidate_component(
                symbol, positions, correlations, threshold)
        if reason is None and len(correlated) + 1 > max_cluster_positions:
            reason = "correlation_cluster_positions_exceeded"
        if reason is None and risk(correlated) + requested > cluster_cap:
            reason = "correlation_cluster_risk_usdt_exceeded"
        if reason is not None:
            rejected.append({**candidate, "allocation_reason": reason})
            continue
        allocated = {**candidate, "symbol": symbol, "side": side,
                     "risk_usdt": str(requested), "allocation_reason": "ACCEPTED"}
        accepted.append(allocated)
        positions.append(allocated)
        seen.add(symbol)
    return {"version": VERSION, "status": "ALLOCATED", "accepted": accepted,
            "rejected": rejected,
            "portfolio": {"positions_after": len(positions),
                          "risk_usdt_after": str(risk(positions)),
                          "aggregate_cap_usdt": str(aggregate_cap),
                          "direction_cap_usdt": str(direction_cap),
                          "cluster_cap_usdt": str(cluster_cap)}}

"""Causal price-event outcome labels for frozen successor snapshots."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


OUTCOME_VERSION = "CPCSuccessorOutcomeV1.0.0"
DEFAULT_HORIZON_MS = 24 * 60 * 60 * 1_000


class OutcomeError(ValueError):
    pass


def _number(value: Any, name: str, *, positive: bool = False) -> float:
    if isinstance(value, bool):
        raise OutcomeError(f"{name}_invalid")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise OutcomeError(f"{name}_missing") from exc
    if not math.isfinite(result) or (positive and result <= 0):
        raise OutcomeError(f"{name}_invalid")
    return result


def _events(
    rows: Sequence[Mapping[str, Any]], *, symbol: str, frozen_at: int
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for raw in rows:
        if not isinstance(raw, Mapping):
            raise OutcomeError("price_event_not_object")
        if str(raw.get("symbol") or "").upper() != symbol:
            raise OutcomeError("price_event_symbol_mismatch")
        if raw.get("source") != "binance_usdm_public_markPrice_1s":
            raise OutcomeError("price_event_source_invalid")
        try:
            event_time = int(raw.get("event_time_ms"))
            sequence_id = int(raw.get("sequence_id"))
        except (TypeError, ValueError) as exc:
            raise OutcomeError("price_event_identity_missing") from exc
        price = _number(raw.get("price"), "price_event_price", positive=True)
        if event_time <= frozen_at:
            continue
        result.append({"event_time_ms": event_time, "sequence_id": sequence_id, "price": price})
    result.sort(key=lambda row: (row["event_time_ms"], row["sequence_id"]))
    identities = [(row["event_time_ms"], row["sequence_id"]) for row in result]
    if len(set(identities)) != len(identities):
        raise OutcomeError("duplicate_price_event_identity")
    return result


def label_outcome(
    *,
    snapshot: Mapping[str, Any],
    price_events: Sequence[Mapping[str, Any]],
    horizon_ms: int = DEFAULT_HORIZON_MS,
    max_initial_gap_ms: int = 5_000,
    max_inter_event_gap_ms: int = 60_000,
) -> dict[str, Any]:
    """Label target/stop/time exit from ordered MARK_PRICE observations."""
    try:
        if not isinstance(snapshot, Mapping) or snapshot.get("schema_version") != "CPCSuccessorSetupSnapshotV1":
            raise OutcomeError("snapshot_schema_invalid")
        if snapshot.get("runtime_authority") != "NONE" or snapshot.get("execution_authority") != "NONE":
            raise OutcomeError("snapshot_authority_invalid")
        snapshot_id = str(snapshot.get("snapshot_id") or "")
        symbol = str(snapshot.get("symbol") or "").upper()
        side = str(snapshot.get("side") or "").lower()
        if not snapshot_id:
            raise OutcomeError("snapshot_id_missing")
        if not symbol.endswith("USDT") or side not in {"long", "short"}:
            raise OutcomeError("snapshot_identity_invalid")
        frozen_at = int(snapshot.get("evidence_frozen_at_ms") or 0)
        if frozen_at <= 0:
            raise OutcomeError("evidence_frozen_at_missing")
        movement = snapshot.get("movement")
        economics = snapshot.get("economics")
        if not isinstance(movement, Mapping) or not isinstance(economics, Mapping):
            raise OutcomeError("snapshot_geometry_missing")
        entry = _number(economics.get("entry_vwap"), "entry_vwap", positive=True)
        risk = _number(movement.get("risk_distance"), "risk_distance", positive=True)
        target_r = _number(economics.get("gross_target_r"), "gross_target_r", positive=True)
        cost_r = _number(economics.get("round_trip_cost_r"), "round_trip_cost_r")
        if cost_r < 0:
            raise OutcomeError("round_trip_cost_r_invalid")
        horizon = int(horizon_ms)
        initial_limit = int(max_initial_gap_ms)
        gap_limit = int(max_inter_event_gap_ms)
        if horizon <= 0 or initial_limit <= 0 or gap_limit <= 0:
            raise OutcomeError("outcome_policy_invalid")
        horizon_end = frozen_at + horizon
        events = _events(price_events, symbol=symbol, frozen_at=frozen_at)
        if not events:
            raise OutcomeError("price_events_missing")
        if events[0]["event_time_ms"] - frozen_at > initial_limit:
            raise OutcomeError("initial_price_event_gap")
        sign = 1.0 if side == "long" else -1.0
        mfe_r = 0.0
        mae_r = 0.0
        previous_time = frozen_at
        last_at_or_before_horizon: dict[str, Any] | None = None
        used = 0
        for event in events:
            event_time = int(event["event_time_ms"])
            if event_time - previous_time > gap_limit:
                raise OutcomeError("inter_event_gap")
            previous_time = event_time
            if event_time > horizon_end:
                break
            last_at_or_before_horizon = event
            used += 1
            directional_r = sign * (float(event["price"]) - entry) / risk
            mfe_r = max(mfe_r, directional_r)
            mae_r = min(mae_r, directional_r)
            target_hit = directional_r >= target_r
            stop_hit = directional_r <= -1.0
            if target_hit or stop_hit:
                gross_r = target_r if target_hit else -1.0
                return {
                    "schema_version": "CPCSuccessorOutcomeV1",
                    "outcome_version": OUTCOME_VERSION,
                    "snapshot_id": snapshot_id,
                    "symbol": symbol,
                    "side": side,
                    "status": "CLOSED",
                    "outcome": "TARGET" if target_hit else "STOP",
                    "closed_at_ms": event_time,
                    "exit_price": float(event["price"]),
                    "gross_r": gross_r,
                    "estimated_net_r_ex_funding": gross_r - cost_r,
                    "mfe_r": mfe_r,
                    "mae_r": mae_r,
                    "events_observed": used,
                    "economic_label": "NET_OF_FROZEN_BOOK_AND_FEES_EX_FUNDING",
                    "funding_cost_status": "NOT_MODELED",
                    "runtime_authority": "NONE",
                    "execution_authority": "NONE",
                    "eligible_for_execution": False,
                }
        if events[-1]["event_time_ms"] < horizon_end:
            raise OutcomeError("outcome_horizon_not_closed")
        if last_at_or_before_horizon is None:
            raise OutcomeError("horizon_price_missing")
        if horizon_end - int(last_at_or_before_horizon["event_time_ms"]) > gap_limit:
            raise OutcomeError("horizon_terminal_gap")
        exit_price = float(last_at_or_before_horizon["price"])
        gross_r = sign * (exit_price - entry) / risk
        return {
            "schema_version": "CPCSuccessorOutcomeV1",
            "outcome_version": OUTCOME_VERSION,
            "snapshot_id": snapshot_id,
            "symbol": symbol,
            "side": side,
            "status": "CLOSED",
            "outcome": "TIME_EXIT",
            "closed_at_ms": horizon_end,
            "exit_price": exit_price,
            "gross_r": gross_r,
            "estimated_net_r_ex_funding": gross_r - cost_r,
            "mfe_r": mfe_r,
            "mae_r": mae_r,
            "events_observed": used,
            "economic_label": "NET_OF_FROZEN_BOOK_AND_FEES_EX_FUNDING",
            "funding_cost_status": "NOT_MODELED",
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
            "eligible_for_execution": False,
        }
    except (OutcomeError, TypeError, ValueError, KeyError) as exc:
        return {
            "schema_version": "CPCSuccessorOutcomeV1",
            "outcome_version": OUTCOME_VERSION,
            "snapshot_id": snapshot.get("snapshot_id") if isinstance(snapshot, Mapping) else None,
            "status": "UNAVAILABLE",
            "reason_codes": [str(exc)],
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
            "eligible_for_execution": False,
        }

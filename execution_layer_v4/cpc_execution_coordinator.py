"""Durable CPC Demo entry coordinator.

The coordinator is the only component allowed to order journal durability,
exact exchange lookup and the single entry submit attempt.  It does not build
alpha intent, price/size orders, or use the legacy V4 alpha path.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from execution_layer_v4.src.cpc_execution_plan import validate_cpc_execution_plan
from research_lab.alpha_program_v1.cpc_execution_journal import CPCExecutionJournal
from research_lab.alpha_program_v1.cpc_trade_intent import validate_cpc_trade_intent
from research_lab.alpha_program_v1.cpc_v4_gateway import LookupStatus, classify_ioc_outcome


TERMINAL_LOCAL_STATES = frozenset({"REJECTED", "CANCELED", "EXPIRED", "CLOSED"})
EXPOSURE_STATES = frozenset({"ACKNOWLEDGED", "PARTIALLY_FILLED", "FILLED",
                             "PROTECTION_PENDING", "PROTECTED_OPEN", "CLOSING"})


def _hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def _journal_identity_payload(plan: Mapping[str, Any]) -> dict[str, Any]:
    request = plan["entry_request"]
    return {
        "intent_id": plan["intent_id"],
        "plan_hash": plan["plan_hash"],
        "symbol": plan["symbol"],
        "client_order_id": request["newClientOrderId"],
        "entry_request_hash": _hash(request),
        "prepared_at_ms": plan["prepared_at_ms"],
    }


def _same_stream(latest: Mapping[str, Any], identity: Mapping[str, Any]) -> bool:
    payload = latest.get("payload")
    if not isinstance(payload, Mapping):
        return False
    # Later events embed the immutable stream identity under ``identity``.
    bound = payload.get("identity") if isinstance(payload.get("identity"), Mapping) else payload
    return all(bound.get(field) == identity.get(field) for field in (
        "intent_id", "plan_hash", "symbol", "client_order_id", "entry_request_hash"
    ))


def _state_from_outcome(outcome: Mapping[str, Any]) -> str:
    classification = outcome.get("classification")
    if classification == "ioc_partial_fill":
        return "PARTIALLY_FILLED"
    if classification == "ioc_full_fill":
        return "FILLED"
    if classification in ("ioc_zero_fill_terminal", "ioc_client_id_not_found"):
        return "CANCELED"
    return "OUTCOME_UNKNOWN"


def execute_cpc_entry_once(
    *, intent: Mapping[str, Any], plan: Mapping[str, Any],
    journal: CPCExecutionJournal, gateway: Any, now_ms: int,
    clock: Callable[[], int] | None = None,
) -> dict[str, Any]:
    """Reconcile first and perform at most one submit transport call."""
    # Structural validity is always required. Time validity is required for a
    # first submit, but an existing durable stream must remain reconcilable
    # after TTL expiry.
    boundary_now_ms = clock() if clock is not None else now_ms
    intent_errors = validate_cpc_trade_intent(intent)
    plan_errors = validate_cpc_execution_plan(plan)
    if intent_errors or plan_errors or plan.get("intent_id") != intent.get("intent_id"):
        return {"status": "REJECTED", "reason": "boundary_validation_failed",
                "intent_errors": intent_errors, "plan_errors": plan_errors, "submitted": False}
    execution_id = plan["execution_id"]
    request = plan["entry_request"]
    identity = _journal_identity_payload(plan)
    with journal.writer():
        latest = journal.replay().get(execution_id)
        if latest is None:
            time_intent_errors = validate_cpc_trade_intent(intent, now_ms=boundary_now_ms)
            time_plan_errors = validate_cpc_execution_plan(plan, now_ms=boundary_now_ms)
            if time_intent_errors or time_plan_errors:
                return {"status": "REJECTED", "reason": "boundary_not_current",
                        "intent_errors": time_intent_errors,
                        "plan_errors": time_plan_errors, "submitted": False}
            latest = journal.append(execution_id=execution_id, state="INTENT_PREPARED", payload=identity)
        elif not _same_stream(latest, identity):
            return {"status": "REJECTED", "reason": "execution_stream_identity_conflict",
                    "submitted": False}
        if latest["state"] in TERMINAL_LOCAL_STATES:
            return {"status": latest["state"], "reason": "terminal_local_state", "submitted": False}

        lookup_event = journal.append(
            execution_id=execution_id, state="LOOKUP_STARTED",
            payload={"identity": identity, "lookup_at_ms": now_ms},
        )
        lookup = gateway.lookup_order_by_client_id(plan["symbol"], request["newClientOrderId"])
        lookup_status = lookup.get("status")
        if lookup_status == LookupStatus.UNKNOWN.value:
            journal.append(execution_id=execution_id, state="OUTCOME_UNKNOWN",
                           payload={"identity": identity, "lookup": lookup, "at_ms": now_ms})
            return {"status": "OUTCOME_UNKNOWN", "lookup": lookup, "submitted": False,
                    "journal_sequence": lookup_event["sequence"] + 1}
        if lookup_status == LookupStatus.FOUND.value:
            outcome = classify_ioc_outcome(request, {"ok": True, "data": lookup.get("order")})
            state = _state_from_outcome(outcome)
            journal.append(execution_id=execution_id, state=state,
                           payload={"identity": identity, "lookup": lookup,
                                    "outcome": outcome, "at_ms": now_ms})
            return {"status": state, "lookup": lookup, "outcome": outcome,
                    "submitted": False, "protection_required": outcome.get("protection_required", False)}
        if lookup_status != LookupStatus.NOT_FOUND.value:
            journal.append(execution_id=execution_id, state="OUTCOME_UNKNOWN",
                           payload={"identity": identity, "lookup": lookup, "at_ms": now_ms})
            return {"status": "OUTCOME_UNKNOWN", "lookup": lookup, "submitted": False}

        # If this stream has ever recorded exchange exposure, a surprising
        # negative lookup is not authority to send another order.
        historical_states = [row["state"] for row in journal.read_events()
                             if row["execution_id"] == execution_id]
        if any(state in EXPOSURE_STATES for state in historical_states):
            journal.append(execution_id=execution_id, state="OUTCOME_UNKNOWN",
                           payload={"identity": identity, "lookup": lookup,
                                    "reason": "not_found_after_exposure_state", "at_ms": now_ms})
            return {"status": "OUTCOME_UNKNOWN", "lookup": lookup, "submitted": False,
                    "reason": "not_found_after_exposure_state"}
        if boundary_now_ms >= plan["valid_until_ms"]:
            journal.append(execution_id=execution_id, state="EXPIRED",
                           payload={"identity": identity, "lookup": lookup,
                                    "reason": "intent_expired_before_submit", "at_ms": now_ms})
            return {"status": "EXPIRED", "reason": "intent_expired_before_submit",
                    "lookup": lookup, "submitted": False}

        prepare_settings = getattr(gateway, "prepare_symbol_settings", None)
        if not callable(prepare_settings):
            journal.append(execution_id=execution_id, state="PREPARE_FAILED",
                           payload={"identity": identity,
                                    "reason": "symbol_settings_gateway_missing", "at_ms": now_ms})
            return {"status": "PREPARE_FAILED", "reason": "symbol_settings_gateway_missing",
                    "submitted": False}
        journal.append(execution_id=execution_id, state="SYMBOL_SETTINGS_STARTED",
                       payload={"identity": identity, "request": plan["margin_request"],
                                "at_ms": now_ms})
        prepared = prepare_settings(
            symbol=plan["symbol"], margin_type=plan["margin_request"]["margin_type"],
            leverage=plan["margin_request"]["leverage"])
        if not isinstance(prepared, Mapping) or prepared.get("status") != "VERIFIED":
            journal.append(execution_id=execution_id, state="PREPARE_FAILED",
                           payload={"identity": identity, "result": prepared, "at_ms": now_ms})
            return {"status": "PREPARE_FAILED", "reason": "symbol_settings_not_verified",
                    "submitted": False, "settings": prepared}
        journal.append(execution_id=execution_id, state="SYMBOL_SETTINGS_VERIFIED",
                       payload={"identity": identity, "result": prepared, "at_ms": now_ms})

        submit_now_ms = clock() if clock is not None else now_ms
        if submit_now_ms >= plan["valid_until_ms"]:
            journal.append(execution_id=execution_id, state="EXPIRED",
                           payload={"identity": identity,
                                    "reason": "intent_expired_after_symbol_settings",
                                    "at_ms": submit_now_ms})
            return {"status": "EXPIRED",
                    "reason": "intent_expired_after_symbol_settings",
                    "submitted": False}

        response = gateway.submit_entry(request)
        outcome = classify_ioc_outcome(request, response)
        if response.get("ok") is True:
            journal.append(execution_id=execution_id, state="ACKNOWLEDGED",
                           payload={"identity": identity, "response": response, "at_ms": now_ms})
            state = _state_from_outcome(outcome)
            journal.append(execution_id=execution_id, state=state,
                           payload={"identity": identity, "outcome": outcome, "at_ms": now_ms})
            return {"status": state, "submitted": True, "response": response,
                    "outcome": outcome,
                    "protection_required": outcome.get("protection_required", False)}

        # Transport/HTTP failure is uncertain. Reconcile the exact ID once;
        # never translate failure into permission for another submit here.
        reconciled = gateway.reconcile_ioc(request, response)
        state = _state_from_outcome(reconciled)
        journal.append(execution_id=execution_id, state=state,
                       payload={"identity": identity, "response": response,
                                "outcome": reconciled, "at_ms": now_ms})
        return {"status": state, "submitted": True, "response": response,
                "outcome": reconciled,
                "protection_required": reconciled.get("protection_required", False)}


def protect_cpc_position_once(
    *, execution_plan: Mapping[str, Any], protection_plan: Mapping[str, Any],
    journal: CPCExecutionJournal, gateway: Any, now_ms: int,
) -> dict[str, Any]:
    """Install and verify one stop plus one target for the exact live fill."""
    execution_id = execution_plan.get("execution_id")
    if (not isinstance(protection_plan, Mapping)
            or protection_plan.get("execution_id") != execution_id
            or protection_plan.get("execution_plan_hash") != execution_plan.get("plan_hash")):
        return {"status": "REJECTED", "reason": "protection_plan_identity_mismatch"}
    unhashed = dict(protection_plan)
    supplied_hash = unhashed.pop("protection_plan_hash", None)
    if not isinstance(supplied_hash, str) or supplied_hash != _hash(unhashed):
        return {"status": "REJECTED", "reason": "protection_plan_hash_mismatch"}
    identity = _journal_identity_payload(execution_plan)
    requests = [("stop", protection_plan.get("stop_request")),
                ("target", protection_plan.get("target_request"))]
    if any(not isinstance(request, Mapping) for _, request in requests):
        return {"status": "REJECTED", "reason": "protection_request_missing"}
    with journal.writer():
        latest = journal.replay().get(execution_id)
        if latest is None or not _same_stream(latest, identity):
            return {"status": "REJECTED", "reason": "execution_stream_missing_or_conflicting"}
        if latest["state"] == "PROTECTED_OPEN":
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="cpc-protection-reverify") as pool:
                futures = {
                    name: pool.submit(
                        gateway.lookup_protection_by_client_id,
                        execution_plan["symbol"], request["newClientOrderId"])
                    for name, request in requests
                }
                verified_existing = {
                    name: future.result() for name, future in futures.items()
                }
            verified_existing = {
                name: lookup for name, lookup in verified_existing.items()
                if lookup.get("status") == LookupStatus.FOUND.value
            }
            if len(verified_existing) == len(requests):
                return {"status": "PROTECTED_OPEN", "submitted_count": 0,
                        "verified": verified_existing}
        journal.append(
            execution_id=execution_id, state="PROTECTION_PENDING",
            payload={"identity": identity, "protection_plan_hash": supplied_hash,
                     "request_hashes": {name: _hash(request) for name, request in requests},
                     "at_ms": now_ms},
        )
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="cpc-protection-lookup") as pool:
            initial = {
                name: pool.submit(
                    gateway.lookup_protection_by_client_id,
                    execution_plan["symbol"], request["newClientOrderId"])
                for name, request in requests
            }
            lookups = {name: future.result() for name, future in initial.items()}
        for name, _ in requests:
            lookup = lookups[name]
            if lookup.get("status") == LookupStatus.UNKNOWN.value:
                journal.append(execution_id=execution_id, state="PROTECTION_FAILED",
                               payload={"identity": identity, "leg": name, "lookup": lookup,
                                        "reason": "protection_lookup_unknown", "at_ms": now_ms})
                return {"status": "PROTECTION_FAILED", "reason": "protection_lookup_unknown",
                        "leg": name, "submitted_count": 0}

        missing = [(name, request) for name, request in requests
                   if lookups[name].get("status") == LookupStatus.NOT_FOUND.value]
        responses: dict[str, Any] = {}
        if missing:
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="cpc-protection-submit") as pool:
                submitted_futures = {
                    name: pool.submit(gateway.submit_protection, request)
                    for name, request in missing
                }
                responses = {name: future.result()
                             for name, future in submitted_futures.items()}
        submitted = len(missing)
        for name, _ in missing:
            response = responses[name]
            if not isinstance(response, Mapping) or response.get("ok") is not True:
                journal.append(execution_id=execution_id, state="PROTECTION_FAILED",
                               payload={"identity": identity, "leg": name, "response": response,
                                        "reason": "protection_submit_failed", "at_ms": now_ms})
                return {"status": "PROTECTION_FAILED", "reason": "protection_submit_failed",
                        "leg": name, "submitted_count": submitted}

        if missing:
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="cpc-protection-verify") as pool:
                verify_futures = {
                    name: pool.submit(
                        gateway.lookup_protection_by_client_id,
                        execution_plan["symbol"], request["newClientOrderId"])
                    for name, request in missing
                }
                for name, future in verify_futures.items():
                    lookups[name] = future.result()
        verified: dict[str, Any] = {}
        for name, _ in requests:
            lookup = lookups[name]
            if lookup.get("status") != LookupStatus.FOUND.value:
                journal.append(execution_id=execution_id, state="PROTECTION_FAILED",
                               payload={"identity": identity, "leg": name, "lookup": lookup,
                                        "reason": "protection_not_verified", "at_ms": now_ms})
                return {"status": "PROTECTION_FAILED", "reason": "protection_not_verified",
                        "leg": name, "submitted_count": submitted}
            verified[name] = lookup
        journal.append(execution_id=execution_id, state="PROTECTED_OPEN",
                       payload={"identity": identity, "verified": verified,
                                "protection_plan_hash": supplied_hash, "at_ms": now_ms})
        return {"status": "PROTECTED_OPEN", "submitted_count": submitted,
                "verified": verified}


def emergency_close_cpc_position_once(
    *, execution_plan: Mapping[str, Any], position: Mapping[str, Any],
    journal: CPCExecutionJournal, gateway: Any, now_ms: int,
    close_reason: str = "protection_failure",
) -> dict[str, Any]:
    """Close only the exact CPC symbol exposure after protection failure."""
    execution_id = execution_plan.get("execution_id")
    identity = _journal_identity_payload(execution_plan)
    if not isinstance(position, Mapping) or position.get("symbol") != execution_plan.get("symbol"):
        return {"status": "REJECTED", "reason": "emergency_position_identity_mismatch"}
    try:
        amount = Decimal(str(position.get("positionAmt")))
    except (InvalidOperation, TypeError, ValueError):
        return {"status": "REJECTED", "reason": "emergency_position_amount_invalid"}
    if not amount.is_finite() or amount == 0 or (
            execution_plan.get("side") == "long" and amount < 0) or (
            execution_plan.get("side") == "short" and amount > 0):
        return {"status": "REJECTED", "reason": "emergency_position_side_invalid"}
    quantity = format(abs(amount).normalize(), "f")
    request = {"symbol": execution_plan["symbol"],
               "side": "SELL" if amount > 0 else "BUY", "type": "MARKET",
               "quantity": quantity, "reduceOnly": True,
               "newClientOrderId": ("cpcx_" + execution_plan["plan_hash"][:20])[:36]}
    if not isinstance(close_reason, str) or not close_reason.strip():
        return {"status": "REJECTED", "reason": "close_reason_invalid"}
    close_reason = close_reason.strip()
    with journal.writer():
        latest = journal.replay().get(execution_id)
        if latest is None or not _same_stream(latest, identity):
            return {"status": "REJECTED", "reason": "execution_stream_missing_or_conflicting"}
        journal.append(execution_id=execution_id, state="CLOSING",
                       payload={"identity": identity, "request": request,
                                "close_reason": close_reason, "at_ms": now_ms})
        response = gateway.submit_entry(request)
        if not isinstance(response, Mapping) or response.get("ok") is not True:
            journal.append(execution_id=execution_id, state="OUTCOME_UNKNOWN",
                           payload={"identity": identity, "response": response,
                                    "reason": "emergency_close_submit_uncertain",
                                    "close_reason": close_reason, "at_ms": now_ms})
            return {"status": "OUTCOME_UNKNOWN", "response": response,
                    "close_reason": close_reason}
        remaining = gateway.open_position(execution_plan["symbol"])
        if remaining is not None:
            journal.append(execution_id=execution_id, state="OUTCOME_UNKNOWN",
                           payload={"identity": identity, "response": response,
                                    "reason": "emergency_close_not_verified",
                                    "close_reason": close_reason, "at_ms": now_ms})
            return {"status": "OUTCOME_UNKNOWN", "response": response,
                    "close_reason": close_reason}
        journal.append(execution_id=execution_id, state="CLOSED",
                       payload={"identity": identity, "response": response,
                                "close_reason": close_reason, "at_ms": now_ms})
        return {"status": "CLOSED", "response": response,
                "close_reason": close_reason}

"""CPC Portfolio V2 Demo coordinator.

Candidate evidence is captured concurrently from one immutable pool. Exchange
writes remain ordered: each fill must become exchange-protected before the next
candidate may dispatch. Unknown outcomes halt the remaining batch.
"""
from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from execution_layer_v4.cpc_execution_coordinator import (
    emergency_close_cpc_position_once, execute_cpc_entry_once,
    protect_cpc_position_once,
)
from execution_layer_v4.cpc_runtime_once import (
    _atomic_json, _now_ms, _read_json, _result,
)
from execution_layer_v4.src.cpc_execution_plan import prepare_cpc_execution_plan
from execution_layer_v4.src.cpc_protection_plan import prepare_cpc_protection_plan
from research_lab.alpha_program_v1.cpc_acceptance import ReservationLedger
from research_lab.alpha_program_v1.cpc_execution_journal import CPCExecutionJournal
from research_lab.alpha_program_v1.cpc_entry_quality import (
    evaluate_continuation_entry, evaluate_directional_alignment,
)
from research_lab.alpha_program_v1.cpc_intent_producer import prepare_cpc_portfolio_trade_intent
from research_lab.alpha_program_v1.cpc_portfolio_decision import decide_candidate_pool
from research_lab.alpha_program_v1.cpc_portfolio_ownership import project_owned_positions
from research_lab.alpha_program_v1.cpc_portfolio_plan import build_allocation_plan
from research_lab.alpha_program_v1.cpc_v4_gateway import (
    DemoSymbolUnavailableError, LookupStatus, build_cpc_v4_gateway,
)


SCHEMA_VERSION = "CPCPortfolioRuntimeCycleV1"
DEMO_ENVIRONMENT = "binance_futures_demo"
PORTFOLIO_CONTEXT_SCHEMA_VERSION = "CPCPortfolioCorrelationContextV1"
FIXED_24H_EXIT_PROFILE = "fixed_single_2r_24h_v1"
FIXED_24H_EXIT_MS = 24 * 60 * 60 * 1_000


def _entry_fill_time_ms(journal: CPCExecutionJournal, execution_id: str) -> int | None:
    """Return the first exchange-proven fill time for one execution stream."""
    fallback = None
    for event in journal.read_events():
        if event.get("execution_id") != execution_id:
            continue
        payload = event.get("payload")
        if not isinstance(payload, Mapping):
            continue
        if event.get("state") == "ACKNOWLEDGED":
            response = payload.get("response")
            data = response.get("data") if isinstance(response, Mapping) else None
            status = str(data.get("status") or "") if isinstance(data, Mapping) else ""
            update_time = data.get("updateTime") if isinstance(data, Mapping) else None
            if status in {"FILLED", "PARTIALLY_FILLED"} and type(update_time) is int and update_time > 0:
                return update_time
        if fallback is None and event.get("state") in {"FILLED", "PARTIALLY_FILLED"}:
            at_ms = payload.get("at_ms")
            if type(at_ms) is int and at_ms > 0:
                fallback = at_ms
    return fallback


def _fixed_24h_time_exit_evidence(
    *, artifact: Mapping[str, Any], journal: CPCExecutionJournal, now_ms: int,
) -> dict[str, Any]:
    """Evaluate the exact 24h contract without inventing missing evidence."""
    intent = artifact.get("intent")
    plan = artifact.get("execution_plan")
    alpha_plan = intent.get("alpha_plan") if isinstance(intent, Mapping) else None
    exit_objective = alpha_plan.get("exit_objective") if isinstance(alpha_plan, Mapping) else None
    protection_spec = plan.get("protection_spec") if isinstance(plan, Mapping) else None
    profile = alpha_plan.get("exit_profile") if isinstance(alpha_plan, Mapping) else None
    if profile != FIXED_24H_EXIT_PROFILE:
        return {"status": "NOT_APPLICABLE", "exit_profile": profile}
    intent_hours = exit_objective.get("horizon_hours") if isinstance(exit_objective, Mapping) else None
    plan_hours = protection_spec.get("horizon_hours") if isinstance(protection_spec, Mapping) else None
    if intent_hours != 24 or plan_hours != 24:
        return {"status": "CONTRACT_MISMATCH", "exit_profile": profile,
                "intent_horizon_hours": intent_hours,
                "plan_horizon_hours": plan_hours}
    execution_id = plan.get("execution_id") if isinstance(plan, Mapping) else None
    if not isinstance(execution_id, str) or not execution_id:
        return {"status": "FILL_EVIDENCE_UNAVAILABLE", "exit_profile": profile,
                "reason": "execution_id_missing"}
    fill_at_ms = _entry_fill_time_ms(journal, execution_id)
    if fill_at_ms is None:
        return {"status": "FILL_EVIDENCE_UNAVAILABLE", "exit_profile": profile,
                "execution_id": execution_id, "reason": "fill_timestamp_missing"}
    due_at_ms = fill_at_ms + FIXED_24H_EXIT_MS
    return {"status": "EXPIRED" if now_ms >= due_at_ms else "ACTIVE",
            "exit_profile": profile, "execution_id": execution_id,
            "fill_at_ms": fill_at_ms, "due_at_ms": due_at_ms,
            "age_ms": max(0, now_ms - fill_at_ms), "horizon_hours": 24}


def _cancel_closed_position_protection(
    *, gateway: Any, protection_plan: Any,
) -> list[dict[str, Any]]:
    """Remove only the exact stop/target identities owned by the closed plan."""
    if not isinstance(protection_plan, Mapping):
        return [{"status": "OUTCOME_UNKNOWN", "reason": "protection_plan_missing"}]
    cancel = getattr(gateway, "cancel_protection_by_client_id", None)
    if not callable(cancel):
        return [{"status": "OUTCOME_UNKNOWN", "reason": "cancel_capability_missing"}]
    results = []
    for name in ("stop_request", "target_request"):
        request = protection_plan.get(name)
        if not isinstance(request, Mapping):
            results.append({"status": "OUTCOME_UNKNOWN", "leg": name,
                            "reason": "protection_request_missing"})
            continue
        results.append({"leg": name, **cancel(
            str(request.get("symbol") or ""),
            str(request.get("newClientOrderId") or ""))})
    return results


def _load_recent_closed_bars(
    path: Path, *, decision_time: int, now_ms: int, max_bytes: int = 262_144,
) -> list[dict[str, Any]]:
    """Read a bounded JSONL tail and return causal bars after the 1h decision."""
    if not path.exists():
        return []
    with path.open("rb") as handle:
        handle.seek(0, 2)
        size = handle.tell()
        start = max(0, size - max_bytes)
        handle.seek(start)
        payload = handle.read()
    if start:
        newline = payload.find(b"\n")
        payload = b"" if newline < 0 else payload[newline + 1:]
    rows: list[dict[str, Any]] = []
    for raw in payload.splitlines():
        if not raw.strip():
            continue
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("confirmation_bar_not_object")
        close_time = value.get("close_time")
        if type(close_time) is int and decision_time < close_time <= now_ms:
            rows.append(value)
    return rows


def _filter_directional_alignment(
    pool: Mapping[str, Any], *, snapshot: Mapping[str, Any],
    entry_quality_policy: Mapping[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    accepted, rejected = [], []
    for candidate in pool.get("candidates") or []:
        result = evaluate_directional_alignment(
            candidate=candidate, snapshot=snapshot, policy=entry_quality_policy)
        if result.get("status") == "PASSED":
            accepted.append(candidate)
        else:
            rejected.append({"candidate_id": candidate.get("candidate_id"),
                             "pool_rank": candidate.get("pool_rank"),
                             "symbol": candidate.get("symbol"),
                             "side": candidate.get("side"),
                             "status": "REJECTED",
                             "stage": "directional_alignment",
                             "reason": ",".join(result.get("reasons") or ["gate_unavailable"]),
                             "gate_evidence": result})
    filtered = dict(pool)
    filtered["candidates"] = accepted
    return filtered, rejected


def _preserve_last_batch(
    current: dict[str, Any], previous: Mapping[str, Any] | None, *, recorded_at_ms: int,
) -> dict[str, Any]:
    """Keep the latest dispatch outcome visible across later WAIT/STALE cycles.

    The status artifact is a latest-state snapshot.  Without this bounded
    carry-forward, a later STALE_POOL cycle erases the actual per-candidate
    outcome from the observer UI and leaves allocation acceptance looking like
    exchange acceptance.
    """
    current["updated_at_ms"] = recorded_at_ms
    previous_batch = previous.get("last_batch") if isinstance(previous, Mapping) else None
    results = current.get("results")
    results = results if isinstance(results, list) else []
    informative = any(
        isinstance(row, Mapping) and row.get("status") != "STALE_CANDIDATE"
        for row in results
    )
    if (current.get("status") in {"BATCH_COMPLETED", "BATCH_HALTED"}
            and (informative or not isinstance(previous_batch, Mapping))):
        plan = current.get("allocation_plan")
        plan = plan if isinstance(plan, Mapping) else {}
        current["last_batch"] = {
            "recorded_at_ms": recorded_at_ms,
            "status": current.get("status"),
            "snapshot_id": current.get("snapshot_id"),
            "allocation_plan_id": plan.get("allocation_plan_id"),
            "halt_reason": current.get("halt_reason"),
            "results": list(results),
        }
    elif isinstance(previous_batch, Mapping):
        current["last_batch"] = dict(previous_batch)
    return current


def _publish_portfolio_context(runtime: Path, rows: list[Mapping[str, Any]]) -> None:
    """Publish only bounded active symbols for the next causal correlation build."""
    symbols = sorted({str(row.get("symbol") or "").strip().upper() for row in rows}
                     - {""})
    if len(symbols) > 32:
        raise RuntimeError("portfolio_context_symbol_limit_exceeded")
    _atomic_json(runtime / "cpc_portfolio_correlation_context.json", {
        "schema_version": PORTFOLIO_CONTEXT_SCHEMA_VERSION,
        "symbols": symbols,
    })


def _load_active_artifacts(runtime: Path, rows: list[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    artifacts: dict[str, dict[str, Any]] = {}
    for row in rows:
        candidate_id = str(row.get("candidate_id") or "")
        path = runtime / "cpc_artifacts" / f"{candidate_id}.json"
        if path.exists():
            value = _read_json(path)
            if isinstance(value, dict):
                artifacts[candidate_id] = value
    return artifacts


def _capture_candidate_batch(
    gateway: Any, candidates: list[Mapping[str, Any]], *, max_workers: int,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    if not candidates:
        return {}, []
    workers = max(1, min(max_workers, len(candidates), 8))
    evidence: dict[str, dict[str, Any]] = {}
    rejected: list[dict[str, Any]] = []
    capture = getattr(gateway, "capture_candidate_static_evidence", None)
    if not callable(capture):
        capture = gateway.capture_candidate_evidence
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="cpc-portfolio-evidence") as pool:
        pending = {pool.submit(capture, row["symbol"]): row
                   for row in candidates}
        for future in as_completed(pending):
            candidate = pending[future]
            try:
                value = future.result()
                if not isinstance(value, Mapping):
                    raise RuntimeError("candidate_evidence_invalid")
                evidence[candidate["candidate_id"]] = dict(value)
            except Exception as exc:
                rejected.append({"candidate_id": candidate.get("candidate_id"),
                                 "symbol": candidate.get("symbol"),
                                 "stage": "candidate_evidence",
                                 "reason": f"{type(exc).__name__}:{exc}"})
    return evidence, rejected


def _filter_demo_execution_pool(
    gateway: Any, pool: Mapping[str, Any], *, max_workers: int,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Remove only symbols proven incompatible with Binance Futures Demo.

    A transient or malformed exchange-info response fails the cycle instead of
    being misclassified as an unsupported symbol.  Public feature generation
    remains unchanged; this is an execution-boundary compatibility check.
    """
    candidates = list(pool.get("candidates") or [])
    if not candidates:
        return dict(pool), []
    workers = max(1, min(max_workers, len(candidates), 8))
    compatible_ids: set[str] = set()
    rejected: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="cpc-demo-universe") as executor:
        pending = {
            executor.submit(gateway.capture_symbol_rules, row["symbol"]): row
            for row in candidates
        }
        for future in as_completed(pending):
            candidate = pending[future]
            try:
                future.result()
                compatible_ids.add(candidate["candidate_id"])
            except DemoSymbolUnavailableError as exc:
                rejected.append({
                    "candidate_id": candidate.get("candidate_id"),
                    "pool_rank": candidate.get("pool_rank"),
                    "symbol": candidate.get("symbol"),
                    "side": candidate.get("side"),
                    "stage": "execution_universe",
                    "status": "REJECTED",
                    "reason": str(exc),
                })
            except Exception:
                raise
    filtered = dict(pool)
    filtered["candidates"] = [
        row for row in candidates if row.get("candidate_id") in compatible_ids
    ]
    rejected.sort(key=lambda row: (row.get("pool_rank") or 0, row.get("symbol") or ""))
    return filtered, rejected


def _capture_portfolio_final_evidence(
    *, gateway: Any, intent_id: str, symbol: str,
    owned_positions: list[Mapping[str, Any]], now: Callable[[], int],
    max_quote_age_ms: int, max_guard_age_ms: int, attempts: int = 5,
    max_alignment_delay_ms: int = 120_000,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    history: list[dict[str, Any]] = []
    last = None
    for attempt in range(1, attempts + 1):
        started = time.monotonic()
        # The portfolio guard is consistently the slower evidence read. Read
        # it first, then capture the short-lived quote immediately afterward.
        # This preserves the exact guard/quote age contracts without the old
        # second alignment pass that deliberately delayed an otherwise-fresh
        # quote by the full guard latency.
        guard = gateway.portfolio_guard(
            intent_id=intent_id, owned_positions=owned_positions)
        quote = gateway.capture_execution_quote(symbol)
        captured_at = now()
        guard_at, quote_at = guard.get("observed_at_ms"), quote.get("observed_at_ms")
        guard_age = captured_at - guard_at if type(guard_at) is int else None
        quote_age = captured_at - quote_at if type(quote_at) is int else None
        timing = {"attempt": attempt,
                  "elapsed_ms": round((time.monotonic() - started) * 1000),
                  "captured_at_ms": captured_at, "guard_age_ms": guard_age,
                  "quote_age_ms": quote_age,
                  "guard_delay_ms": 0,
                  "quote_delay_ms": 0}
        history.append(dict(timing)); timing["attempts"] = list(history)
        last = guard, quote, timing
        if (guard.get("status") == "ALLOWED"
                and guard_age is not None and 0 <= guard_age <= max_guard_age_ms
                and quote_age is not None and 0 <= quote_age <= max_quote_age_ms):
            return last
        if type(guard_at) is not int or type(quote_at) is not int:
            break
    if last is None:
        raise RuntimeError("portfolio_final_evidence_unavailable")
    return last


def _release_with_portfolio_proof(
    *, ledger: ReservationLedger, produced: Mapping[str, Any], gateway: Any,
    owned_positions: list[Mapping[str, Any]], at_ms: int,
) -> bool:
    plan = produced["draft"]["plan"]
    reservation = produced["evidence"]["portfolio_reservation"]
    guard = gateway.portfolio_guard(
        intent_id=produced["intent"]["intent_id"], owned_positions=owned_positions,
        observed_at_ms=at_ms)
    if guard.get("status") != "ALLOWED":
        ledger.transition(reference=reservation["reference"], draft_id=plan["draft_id"],
                          candidate_id=plan["candidate_id"], to_state="UNKNOWN", at_ms=at_ms)
        return False
    ledger.transition(
        reference=reservation["reference"], draft_id=plan["draft_id"],
        candidate_id=plan["candidate_id"], to_state="RELEASED", at_ms=at_ms,
        reconciliation={"status": "SUCCESS", "reference": guard["reference"],
                        "observed_at_ms": guard["observed_at_ms"],
                        "candidate_id": plan["candidate_id"],
                        "has_open_exposure": False})
    return True


def _recover_open_portfolio(
    *, runtime: Path, ledger: ReservationLedger, gateway: Any,
    active: list[Mapping[str, Any]], now: Callable[[], int],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    """Reconcile every active state without issuing a new recovery entry."""
    journal = CPCExecutionJournal(runtime / "cpc_execution_events.jsonl")
    artifacts = _load_active_artifacts(runtime, active)
    surviving_rows: list[Mapping[str, Any]] = []
    pending_release: list[Mapping[str, Any]] = []
    results: list[dict[str, Any]] = []
    unresolved = False
    for row in active:
        candidate_id = str(row.get("candidate_id") or "")
        state = str(row.get("state") or "")
        if state == "RESERVED":
            ledger.transition(reference=row["reference"], draft_id=row["draft_id"],
                              candidate_id=row["candidate_id"], to_state="RELEASED",
                              at_ms=now())
            results.append({"candidate_id": candidate_id,
                            "status": "RECOVERED_UNSUBMITTED_RESERVATION_RELEASED"})
            continue
        artifact = artifacts.get(candidate_id)
        if not isinstance(artifact, Mapping):
            results.append({"candidate_id": candidate_id,
                            "status": "RECOVERY_ARTIFACT_MISSING"})
            unresolved = True
            continue
        plan, evidence = artifact.get("execution_plan"), artifact.get("market_evidence")
        intent = artifact.get("intent")
        if (not isinstance(plan, Mapping) or not isinstance(evidence, Mapping)
                or not isinstance(intent, Mapping)):
            results.append({"candidate_id": candidate_id,
                            "status": "RECOVERY_ARTIFACT_INVALID"})
            unresolved = True
            continue
        position = gateway.open_position(plan["symbol"])
        if state in {"SUBMITTING", "UNKNOWN"}:
            request = plan.get("entry_request")
            client_id = request.get("newClientOrderId") if isinstance(request, Mapping) else None
            lookup = gateway.lookup_order_by_client_id(plan["symbol"], client_id)
            if lookup.get("status") == LookupStatus.UNKNOWN.value:
                results.append({"candidate_id": candidate_id,
                                "status": "RECOVERY_ENTRY_LOOKUP_UNKNOWN"})
                unresolved = True
                continue
            if lookup.get("status") == LookupStatus.NOT_FOUND.value:
                if position is not None:
                    results.append({"candidate_id": candidate_id,
                                    "status": "RECOVERY_ENTRY_MISSING_WITH_POSITION"})
                    unresolved = True
                else:
                    pending_release.append(row)
                    results.append({"candidate_id": candidate_id,
                                    "status": "RECOVERY_ENTRY_NOT_FOUND_PENDING_GUARD"})
                continue
            entry = execute_cpc_entry_once(
                intent=intent, plan=plan, journal=journal, gateway=gateway,
                now_ms=now(), clock=now)
            if entry.get("status") in {"CANCELED", "EXPIRED", "REJECTED", "PREPARE_FAILED"}:
                if position is not None:
                    results.append({"candidate_id": candidate_id,
                                    "status": "RECOVERY_TERMINAL_ENTRY_WITH_POSITION"})
                    unresolved = True
                else:
                    pending_release.append(row)
                    results.append({"candidate_id": candidate_id,
                                    "status": "RECOVERY_TERMINAL_ENTRY_PENDING_GUARD"})
                continue
            if entry.get("status") not in {"FILLED", "PARTIALLY_FILLED"}:
                results.append({"candidate_id": candidate_id,
                                "status": "RECOVERY_ENTRY_OUTCOME_UNKNOWN"})
                unresolved = True
                continue
            position = gateway.open_position(plan["symbol"])
            if position is None:
                results.append({"candidate_id": candidate_id,
                                "status": "RECOVERY_FILLED_POSITION_NOT_VISIBLE"})
                unresolved = True
                continue
        if position is None:
            pending_release.append(row)
            results.append({"candidate_id": candidate_id, "status": "RECOVERY_CLOSED_PENDING_GUARD"})
            continue
        time_exit = _fixed_24h_time_exit_evidence(
            artifact=artifact, journal=journal, now_ms=now())
        if time_exit["status"] == "EXPIRED":
            closed = emergency_close_cpc_position_once(
                execution_plan=plan, position=position, journal=journal,
                gateway=gateway, now_ms=now(), close_reason="time_exit_24h")
            if closed.get("status") == "CLOSED":
                cleanup = _cancel_closed_position_protection(
                    gateway=gateway, protection_plan=artifact.get("protection_plan"))
                pending_release.append(row)
                results.append({"candidate_id": candidate_id,
                                "status": "TIME_EXIT_CLOSED_PENDING_GUARD",
                                "time_exit": time_exit, "close": closed,
                                "protection_cleanup": cleanup})
            else:
                unresolved = True
                results.append({"candidate_id": candidate_id,
                                "status": "TIME_EXIT_OUTCOME_UNKNOWN",
                                "time_exit": time_exit, "close": closed})
            continue
        time_exit_unresolved = time_exit["status"] in {
            "CONTRACT_MISMATCH", "FILL_EVIDENCE_UNAVAILABLE"}
        if time_exit_unresolved:
            unresolved = True
        protection = artifact.get("protection_plan")
        if not isinstance(protection, Mapping):
            prepared = prepare_cpc_protection_plan(
                execution_plan=plan, position=position, rules=evidence["rules"],
                mark_price=gateway.mark_price(plan["symbol"]), now_ms=now())
            if prepared.get("status") == "PROTECTION_PLAN_READY":
                protection = prepared["plan"]
                artifact = dict(artifact); artifact["protection_plan"] = protection
                _atomic_json(runtime / "cpc_artifacts" / f"{candidate_id}.json", artifact)
                artifacts[candidate_id] = artifact
            else:
                protection = None
        protected = ({"status": "PROTECTION_FAILED", "reason": "protection_plan_unavailable"}
                     if not isinstance(protection, Mapping)
                     else protect_cpc_position_once(
                         execution_plan=plan, protection_plan=protection,
                         journal=journal, gateway=gateway, now_ms=now()))
        if protected.get("status") == "PROTECTED_OPEN":
            artifact = dict(artifacts[candidate_id]); artifact["protection_result"] = protected
            _atomic_json(runtime / "cpc_artifacts" / f"{candidate_id}.json", artifact)
            artifacts[candidate_id] = artifact
            if state != "OPEN":
                ledger.transition(
                    reference=row["reference"], draft_id=row["draft_id"],
                    candidate_id=row["candidate_id"], to_state="OPEN", at_ms=now())
                row = {**dict(row), "state": "OPEN"}
            surviving_rows.append(row)
            results.append({"candidate_id": candidate_id, "status": "RECOVERED_PROTECTED",
                            "time_exit": time_exit})
            continue
        closed = emergency_close_cpc_position_once(
            execution_plan=plan, position=position, journal=journal,
            gateway=gateway, now_ms=now())
        if closed.get("status") == "CLOSED":
            pending_release.append(row)
            results.append({"candidate_id": candidate_id,
                            "status": "RECOVERY_EMERGENCY_CLOSED_PENDING_GUARD"})
        else:
            unresolved = True
            results.append({"candidate_id": candidate_id,
                            "status": "RECOVERY_PROTECTION_FAILED_OUTCOME_UNKNOWN"})
    ownership = project_owned_positions(
        active_reservations=surviving_rows,
        artifacts_by_candidate=artifacts)
    if ownership.get("status") != "READY":
        return results, [], True
    claims = list(ownership["claims"])
    recovery_guard_at = now()
    guard = gateway.portfolio_guard(
        intent_id="cpc-portfolio-recovery", owned_positions=claims,
        observed_at_ms=recovery_guard_at)
    if guard.get("status") != "ALLOWED":
        results.append({"status": "RECOVERY_PORTFOLIO_GUARD_REJECTED",
                        "reasons": guard.get("reasons")})
        return results, claims, True
    for row in pending_release:
        ledger.transition(
            reference=row["reference"], draft_id=row["draft_id"],
            candidate_id=row["candidate_id"], to_state="RELEASED", at_ms=recovery_guard_at,
            reconciliation={"status": "SUCCESS", "reference": guard["reference"],
                            "observed_at_ms": guard["observed_at_ms"],
                            "candidate_id": row["candidate_id"],
                            "has_open_exposure": False})
        results.append({"candidate_id": row["candidate_id"], "status": "RECOVERED_RELEASED"})
    return results, claims, unresolved


def run_cpc_portfolio_cycle(
    *, root: Path, settings: Mapping[str, Any], policy: Mapping[str, Any],
    gateway: Any, now: Callable[[], int] = _now_ms,
    entry_quality_policy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    runtime = root / "research_lab" / "runtime"
    if settings.get("environment") != DEMO_ENVIRONMENT:
        return _result("DISABLED", reason="settings_not_demo", schema_version=SCHEMA_VERSION)
    if settings.get("order_submit_enabled") is not True:
        return _result("DISABLED", reason="v4_order_submit_disabled", schema_version=SCHEMA_VERSION)
    if (policy.get("schema_version") != "CPCPortfolioRiskApprovalCardV2"
            or policy.get("approval_status") != "APPROVED"
            or policy.get("automatic_execution_enabled") is not True):
        return _result("DISABLED", reason="cpc_portfolio_execution_not_enabled",
                       schema_version=SCHEMA_VERSION)

    snapshot = _read_json(runtime / "cpc_feature_snapshot.json")
    published_pool = _read_json(runtime / "cpc_portfolio_candidate_pool.json")
    correlations = _read_json(runtime / "cpc_portfolio_correlations.json")
    if (published_pool.get("snapshot_id") != snapshot.get("snapshot_id")
            or correlations.get("snapshot_id") != snapshot.get("snapshot_id")):
        return _result("UNAVAILABLE", reason="portfolio_snapshot_lineage_mismatch",
                       schema_version=SCHEMA_VERSION)

    ledger = ReservationLedger(runtime / "cpc_runtime.sqlite3")
    pool = decide_candidate_pool(
        snapshot, decision_time=snapshot.get("decision_time"),
        last_selected=ledger.last_selected())
    published_ids = {row.get("candidate_id")
                     for row in published_pool.get("candidates", ())
                     if isinstance(row, Mapping)}
    if any(row.get("candidate_id") not in published_ids for row in pool.get("candidates", ())):
        return _result("UNAVAILABLE", reason="effective_pool_not_subset_of_published_pool",
                       schema_version=SCHEMA_VERSION)
    active = ledger.active_reservations()
    _publish_portfolio_context(runtime, active)
    recovery, owned_positions, unresolved = _recover_open_portfolio(
        runtime=runtime, ledger=ledger, gateway=gateway, active=active, now=now)
    if unresolved:
        return _result("NO_NEW_ENTRY", reason="portfolio_recovery_unresolved",
                       recovery=recovery, schema_version=SCHEMA_VERSION)
    active = ledger.active_reservations()

    # An empty strategy pool is an ordinary WAIT outcome, not an allocation
    # infrastructure failure. Recovery must run first so existing exposure is
    # still reverified even when the current closed bar has no new candidate.
    if not pool.get("candidates"):
        return _result("WAIT", reason="no_eligible_candidate",
                       recovery=recovery, schema_version=SCHEMA_VERSION)

    # Signal validity belongs to the closed 1h decision.  The much shorter
    # per-entry attempt TTL starts only after a candidate is discovered and
    # accepted; conflating these clocks made late-published snapshots stale
    # before execution could inspect them.
    signal_validity_seconds = int(
        policy.get("signal_validity_seconds", policy["intent_ttl_seconds"]))
    expires_at = int(pool["decision_time"]) + 1 + signal_validity_seconds * 1000
    if now() >= expires_at:
        return _result("STALE_POOL", reason="signal_window_expired",
                       snapshot_id=pool.get("snapshot_id"),
                       decision_time=pool.get("decision_time"),
                       expires_at_ms=expires_at, recovery=recovery,
                       schema_version=SCHEMA_VERSION)

    directional_rejected: list[dict[str, Any]] = []
    if entry_quality_policy is not None:
        pool, directional_rejected = _filter_directional_alignment(
            pool, snapshot=snapshot, entry_quality_policy=entry_quality_policy)
        if not pool.get("candidates"):
            return _result("WAIT", reason="no_directionally_aligned_candidate",
                           results=directional_rejected,
                           recovery=recovery, schema_version=SCHEMA_VERSION)

    pool, execution_universe_rejected = _filter_demo_execution_pool(
        gateway, pool,
        max_workers=int(policy.get("candidate_evidence_workers", 4)))
    if not pool.get("candidates"):
        return _result("WAIT", reason="no_demo_compatible_candidate",
                       execution_universe_rejected=execution_universe_rejected,
                       recovery=recovery, schema_version=SCHEMA_VERSION)

    allocation_plan = build_allocation_plan(
        pool=pool, correlations=correlations,
        active_positions=owned_positions, policy=policy)
    if allocation_plan.get("status") != "ALLOCATION_READY":
        return _result("WAIT", reason="allocation_plan_unavailable",
                       allocation_plan=allocation_plan,
                       execution_universe_rejected=execution_universe_rejected,
                       recovery=recovery,
                       schema_version=SCHEMA_VERSION)
    accepted = list(allocation_plan["allocation"]["accepted"])
    if not accepted:
        return _result("WAIT", reason="no_portfolio_capacity_or_candidate",
                       allocation_plan=allocation_plan,
                       execution_universe_rejected=execution_universe_rejected,
                       recovery=recovery,
                       schema_version=SCHEMA_VERSION)
    evidence_by_id, results = _capture_candidate_batch(
        gateway, accepted, max_workers=int(policy.get("candidate_evidence_workers", 4)))
    results = directional_rejected + results
    journal = CPCExecutionJournal(runtime / "cpc_execution_events.jsonl")
    halt_reason = None
    for candidate in accepted:
        candidate_id = candidate["candidate_id"]
        evidence = evidence_by_id.get(candidate_id)
        if evidence is None:
            continue
        try:
            # Batch capture intentionally parallelizes slower fee/rules reads.
            # A fast candidate quote can age while another candidate finishes;
            # refresh only the quote and account commission immediately before
            # immutable intent/cost construction. Ordered protection for an
            # earlier candidate can age both pieces of batch evidence. This
            # does not renew snapshot, candidate or TTL.
            evidence = dict(evidence)
            commission = evidence.get("commission")
            commission_at = (commission.get("observed_at_ms")
                             if isinstance(commission, Mapping) else None)
            refresh_at = now()
            commission_age = (refresh_at - commission_at
                              if type(commission_at) is int else None)
            if (commission_age is None or commission_age < 0
                    or commission_age > int(policy["max_commission_age_ms"])):
                evidence["commission"] = gateway.capture_execution_commission(
                    candidate["symbol"])
            # Quote has the tighter freshness contract (2 s versus the
            # commission's 60 s), so it must be the last sequential read.
            evidence["quote"] = gateway.capture_execution_quote(candidate["symbol"])
        except Exception as exc:
            results.append({"candidate_id": candidate_id, "symbol": candidate["symbol"],
                            "status": "REJECTED", "stage": "candidate_execution_evidence_refresh",
                            "reason": f"{type(exc).__name__}:{exc}"})
            continue
        entry_gate = None
        if entry_quality_policy is not None:
            try:
                bars = _load_recent_closed_bars(
                    root / "ws_collector" / "data" / "klines"
                    / candidate["symbol"] / "5m.jsonl",
                    decision_time=int(candidate["decision_time"]), now_ms=now())
                entry_gate = evaluate_continuation_entry(
                    candidate=candidate, snapshot=snapshot, closed_5m_bars=bars,
                    quote=evidence["quote"], policy=entry_quality_policy,
                    now_ms=now())
            except Exception as exc:
                entry_gate = {"status": "UNAVAILABLE", "gate": "continuation_entry",
                              "reason": f"{type(exc).__name__}:{exc}"}
            if entry_gate.get("status") != "READY":
                gate_status = str(entry_gate.get("status") or "UNAVAILABLE")
                results.append({"candidate_id": candidate_id,
                                "symbol": candidate["symbol"],
                                "side": candidate.get("side"),
                                "status": gate_status,
                                "stage": "continuation_entry",
                                "reason": entry_gate.get("reason"),
                                "gate_evidence": entry_gate})
                continue
        prepared_at = now()
        if prepared_at >= expires_at:
            results.append({"candidate_id": candidate_id, "symbol": candidate["symbol"],
                            "status": "STALE_CANDIDATE"})
            continue
        produced = prepare_cpc_portfolio_trade_intent(
            feature_snapshot=snapshot, candidate=candidate,
            allocation_plan=allocation_plan, quote=evidence["quote"],
            commission=evidence["commission"], symbol_rules=evidence["rules"],
            approved_policy=policy, reservation_ledger=ledger,
            now_ms=prepared_at, enabled=True)
        if produced.get("status") != "TRADE_INTENT_READY":
            results.append({"candidate_id": candidate_id, "symbol": candidate["symbol"],
                            "status": "REJECTED", "stage": produced.get("failed_step"),
                            "reason": produced.get("reason")})
            continue
        intent = produced["intent"]
        guard, quote, timing = _capture_portfolio_final_evidence(
            gateway=gateway, intent_id=intent["intent_id"], symbol=candidate["symbol"],
            owned_positions=owned_positions, now=now,
            max_quote_age_ms=int(policy["max_quote_age_ms"]),
            max_guard_age_ms=int(policy["max_final_guard_age_ms"]))
        plan_at = int(timing["captured_at_ms"])
        if guard.get("status") != "ALLOWED":
            released = _release_with_portfolio_proof(
                ledger=ledger, produced=produced, gateway=gateway,
                owned_positions=owned_positions, at_ms=plan_at)
            results.append({"candidate_id": candidate_id, "symbol": candidate["symbol"],
                            "status": "REJECTED", "stage": "portfolio_guard",
                            "reasons": guard.get("reasons"), "released": released})
            if not released:
                halt_reason = "guard_rejection_release_unproven"
                break
            continue
        execution_policy = {
            "status": "APPROVED", "environment": DEMO_ENVIRONMENT,
            "entry_execution_model": policy["entry_execution_model"],
            "leverage": policy["leverage"], "margin_type": policy["margin_type"],
            "max_quote_age_ms": policy["max_quote_age_ms"],
            "max_final_guard_age_ms": policy["max_final_guard_age_ms"],
            "max_entry_adverse_band_bp": policy["max_entry_adverse_band_bp"],
            "max_demo_spread_bp": policy["max_demo_spread_bp"]}
        planned = prepare_cpc_execution_plan(
            intent=intent, quote=quote, rules=evidence["rules"],
            execution_policy=execution_policy, final_guard=guard, now_ms=plan_at)
        if planned.get("status") != "EXECUTION_PLAN_READY":
            released = _release_with_portfolio_proof(
                ledger=ledger, produced=produced, gateway=gateway,
                owned_positions=owned_positions, at_ms=plan_at)
            results.append({"candidate_id": candidate_id, "symbol": candidate["symbol"],
                            "status": "REJECTED", "stage": "execution_plan",
                            "reason": planned.get("reason"), "released": released,
                            "final_evidence_timing": timing})
            if not released:
                halt_reason = "plan_rejection_release_unproven"
                break
            continue
        plan = planned["plan"]
        artifact = {"schema_version": "CPCPortfolioRuntimeArtifactV2",
                    "candidate": candidate, "allocation_plan_id": allocation_plan["allocation_plan_id"],
                    "intent": intent, "execution_plan": plan, "producer": produced,
                    "entry_quality_gate": entry_gate,
                    "market_evidence": evidence, "execution_quote": quote,
                    "final_guard": guard, "final_evidence_timing": timing,
                    "prepared_at_ms": plan_at}
        artifact_path = runtime / "cpc_artifacts" / f"{candidate_id}.json"
        _atomic_json(artifact_path, artifact)
        reservation = produced["evidence"]["portfolio_reservation"]
        draft = produced["draft"]["plan"]
        ledger.accept_selection(
            candidate_id=draft["candidate_id"], symbol=draft["symbol"],
            decision_time_ms=draft["decision_time"], accepted_at_ms=plan_at,
            reservation_reference=reservation["reference"])
        ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                          candidate_id=draft["candidate_id"], to_state="SUBMITTING", at_ms=plan_at)
        entry = execute_cpc_entry_once(
            intent=intent, plan=plan, journal=journal, gateway=gateway,
            now_ms=now(), clock=now)
        if entry.get("status") in {"CANCELED", "EXPIRED", "REJECTED", "PREPARE_FAILED"}:
            released = _release_with_portfolio_proof(
                ledger=ledger, produced=produced, gateway=gateway,
                owned_positions=owned_positions, at_ms=now())
            results.append({"candidate_id": candidate_id, "symbol": candidate["symbol"],
                            "status": entry.get("status"), "entry": entry,
                            "released": released, "artifact": artifact_path.as_posix()})
            if not released:
                halt_reason = "terminal_entry_release_unproven"
                break
            continue
        if entry.get("status") not in {"FILLED", "PARTIALLY_FILLED"}:
            ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                              candidate_id=draft["candidate_id"], to_state="UNKNOWN", at_ms=now())
            results.append({"candidate_id": candidate_id, "symbol": candidate["symbol"],
                            "status": "OUTCOME_UNKNOWN", "entry": entry,
                            "artifact": artifact_path.as_posix()})
            halt_reason = "entry_outcome_unknown"
            break
        position = gateway.open_position(plan["symbol"])
        if not isinstance(position, Mapping):
            ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                              candidate_id=draft["candidate_id"], to_state="UNKNOWN", at_ms=now())
            results.append({"candidate_id": candidate_id, "symbol": candidate["symbol"],
                            "status": "OUTCOME_UNKNOWN", "reason": "filled_position_not_visible"})
            halt_reason = "filled_position_not_visible"
            break
        protection = prepare_cpc_protection_plan(
            execution_plan=plan, position=position, rules=evidence["rules"],
            mark_price=gateway.mark_price(plan["symbol"]), now_ms=now())
        if protection.get("status") == "PROTECTION_PLAN_READY":
            artifact["protection_plan"] = protection["plan"]
            _atomic_json(artifact_path, artifact)
            protected = protect_cpc_position_once(
                execution_plan=plan, protection_plan=protection["plan"],
                journal=journal, gateway=gateway, now_ms=now())
        else:
            protected = {"status": "PROTECTION_FAILED", "reason": protection.get("reason")}
        if protected.get("status") == "PROTECTED_OPEN":
            artifact["protection_result"] = protected
            _atomic_json(artifact_path, artifact)
            ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                              candidate_id=draft["candidate_id"], to_state="OPEN", at_ms=now())
            claim = {"candidate_id": candidate_id, "symbol": plan["symbol"],
                     "side": plan["side"], "reservation_reference": reservation["reference"],
                     "protection_client_ids": [
                         protection["plan"]["stop_request"]["newClientOrderId"],
                         protection["plan"]["target_request"]["newClientOrderId"]],
                     "risk_usdt": produced["geometry"]["geometry"]["stop_risk_usdt"]}
            owned_positions.append(claim)
            results.append({"candidate_id": candidate_id, "symbol": candidate["symbol"],
                            "status": "PROTECTED_OPEN", "entry": entry,
                            "protection": protected, "artifact": artifact_path.as_posix()})
            continue
        closed = emergency_close_cpc_position_once(
            execution_plan=plan, position=position, journal=journal,
            gateway=gateway, now_ms=now())
        if closed.get("status") == "CLOSED":
            released = _release_with_portfolio_proof(
                ledger=ledger, produced=produced, gateway=gateway,
                owned_positions=owned_positions, at_ms=now())
            results.append({"candidate_id": candidate_id, "symbol": candidate["symbol"],
                            "status": "EMERGENCY_CLOSED" if released else "OUTCOME_UNKNOWN",
                            "protection": protected, "close": closed,
                            "artifact": artifact_path.as_posix()})
            if released:
                continue
        else:
            ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                              candidate_id=draft["candidate_id"], to_state="UNKNOWN", at_ms=now())
        halt_reason = "protection_failure_outcome_unknown"
        break
    status = "BATCH_HALTED" if halt_reason else "BATCH_COMPLETED"
    _publish_portfolio_context(runtime, owned_positions)
    return _result(status, schema_version=SCHEMA_VERSION,
                   snapshot_id=snapshot.get("snapshot_id"),
                   allocation_plan=allocation_plan,
                   execution_universe_rejected=execution_universe_rejected,
                   results=results,
                   halt_reason=halt_reason, recovery=recovery,
                   owned_positions_after=owned_positions)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--settings", type=Path,
                        default=Path("execution_layer_v4/config/settings.json"))
    parser.add_argument("--policy", type=Path,
                        default=Path("research_lab/config/cpc_portfolio_demo_policy_v2.json"))
    parser.add_argument("--entry-quality-policy", type=Path,
                        default=Path("research_lab/config/cpc_entry_quality_policy_v1.json"))
    args = parser.parse_args()
    root = args.root.resolve()
    settings, policy = _read_json(root / args.settings), _read_json(root / args.policy)
    entry_quality_policy = _read_json(root / args.entry_quality_policy)
    status_path = root / "research_lab/runtime/cpc_portfolio_runtime_status.json"
    try:
        previous = _read_json(status_path)
    except (FileNotFoundError, ValueError, json.JSONDecodeError):
        previous = None
    gateway = build_cpc_v4_gateway(settings)
    try:
        result = run_cpc_portfolio_cycle(
            root=root, settings=settings, policy=policy, gateway=gateway,
            entry_quality_policy=entry_quality_policy)
    except Exception as exc:
        result = _result("UNAVAILABLE", schema_version=SCHEMA_VERSION,
                         reason=f"{type(exc).__name__}:{exc}")
    result = _preserve_last_batch(result, previous, recorded_at_ms=_now_ms())
    _atomic_json(status_path, result)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result["status"] not in {"UNAVAILABLE", "BATCH_HALTED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

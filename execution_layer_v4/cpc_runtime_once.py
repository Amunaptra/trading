"""One recovery-first CPC Demo execution cycle.

The runner consumes the bounded feature snapshot, obtains fresh Demo evidence,
builds the immutable alpha intent, lets execution build the exchange request,
journals before every write, and installs one stop plus one 2R target.  It is
Demo-only and has no legacy signal/order-builder dependency.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable

from execution_layer_v4.cpc_execution_coordinator import (
    emergency_close_cpc_position_once, execute_cpc_entry_once,
    protect_cpc_position_once,
)
from execution_layer_v4.src.cpc_execution_plan import prepare_cpc_execution_plan
from execution_layer_v4.src.cpc_protection_plan import prepare_cpc_protection_plan
from research_lab.alpha_program_v1.cpc_acceptance import ReservationLedger
from research_lab.alpha_program_v1.cpc_demo_decision import decide
from research_lab.alpha_program_v1.cpc_execution_journal import CPCExecutionJournal
from research_lab.alpha_program_v1.cpc_intent_producer import prepare_cpc_trade_intent_from_snapshot
from research_lab.alpha_program_v1.cpc_v4_gateway import build_cpc_v4_gateway


SCHEMA_VERSION = "CPCRuntimeCycleV1"
DEMO_ENVIRONMENT = "binance_futures_demo"


def _now_ms() -> int:
    return time.time_ns() // 1_000_000


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"json_object_required:{path}")
    return value


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, sort_keys=True, separators=(",", ":"), allow_nan=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _result(status: str, **fields: Any) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "status": status, **fields}


def _capture_final_evidence(
    *, gateway: Any, intent_id: str, symbol: str, now: Callable[[], int],
    max_quote_age_ms: int, max_guard_age_ms: int, attempts: int = 5,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Align independent slow Demo reads without weakening freshness limits."""
    quote_delay = guard_delay = 0.0
    last: tuple[dict[str, Any], dict[str, Any], dict[str, Any]] | None = None
    history: list[dict[str, Any]] = []
    for attempt in range(1, attempts + 1):
        def guarded_call(delay: float, fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
            if delay > 0:
                time.sleep(delay)
            return fn()

        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="cpc-final-evidence") as pool:
            guard_future = pool.submit(
                guarded_call, guard_delay,
                lambda: gateway.final_guard(intent_id=intent_id))
            quote_future = pool.submit(
                guarded_call, quote_delay,
                lambda: gateway.capture_execution_quote(symbol))
            guard = guard_future.result()
            quote = quote_future.result()
        captured_at = now()
        guard_at = guard.get("observed_at_ms")
        quote_at = quote.get("observed_at_ms")
        guard_age = captured_at - guard_at if type(guard_at) is int else None
        quote_age = captured_at - quote_at if type(quote_at) is int else None
        timing = {
            "attempt": attempt,
            "elapsed_ms": round((time.monotonic() - started) * 1000),
            "captured_at_ms": captured_at,
            "guard_age_ms": guard_age,
            "quote_age_ms": quote_age,
            "guard_delay_ms": round(guard_delay * 1000),
            "quote_delay_ms": round(quote_delay * 1000),
        }
        history.append(dict(timing))
        timing["attempts"] = list(history)
        last = guard, quote, timing
        if (guard.get("status") == "ALLOWED"
                and guard_age is not None and 0 <= guard_age <= max_guard_age_ms
                and quote_age is not None and 0 <= quote_age <= max_quote_age_ms):
            return guard, quote, timing
        if type(guard_at) is not int or type(quote_at) is not int:
            break
        # Delay whichever operation produced the older observation. The next
        # bounded attempt should finish both around the same wall-clock point.
        skew_ms = guard_at - quote_at
        guard_delay = min(max(-skew_ms, 0) / 1000, 30.0)
        quote_delay = min(max(skew_ms, 0) / 1000, 30.0)
    if last is None:
        raise RuntimeError("final_evidence_unavailable")
    return last


def _release_flat(*, ledger: ReservationLedger, produced: Mapping[str, Any],
                  guard: Mapping[str, Any], at_ms: int) -> dict[str, Any]:
    plan = produced["draft"]["plan"]
    reservation = produced["evidence"]["portfolio_reservation"]
    return ledger.transition(
        reference=reservation["reference"], draft_id=plan["draft_id"],
        candidate_id=plan["candidate_id"], to_state="RELEASED", at_ms=at_ms,
        reconciliation={"status": "SUCCESS", "reference": guard["reference"],
                        "observed_at_ms": guard["observed_at_ms"],
                        "candidate_id": plan["candidate_id"],
                        "has_open_exposure": False},
    )


def _release_row_flat(*, ledger: ReservationLedger, row: Mapping[str, Any],
                      guard: Mapping[str, Any], at_ms: int) -> None:
    ledger.transition(
        reference=row["reference"], draft_id=row["draft_id"],
        candidate_id=row["candidate_id"], to_state="RELEASED", at_ms=at_ms,
        reconciliation={"status": "SUCCESS", "reference": guard["reference"],
                        "observed_at_ms": guard["observed_at_ms"],
                        "candidate_id": row["candidate_id"],
                        "has_open_exposure": False})


def reconcile_before_new_entry(*, root: Path, ledger: ReservationLedger,
                               gateway: Any, now: Callable[[], int]) -> list[dict[str, Any]]:
    """Reconcile all durable capacity before permitting a new selection."""
    runtime = root / "research_lab" / "runtime"
    journal = CPCExecutionJournal(runtime / "cpc_execution_events.jsonl")
    results: list[dict[str, Any]] = []
    for row in ledger.active_reservations():
        artifact_path = runtime / "cpc_artifacts" / f"{row['candidate_id']}.json"
        if not artifact_path.exists():
            # RESERVED without a durable execution artifact cannot have passed
            # the journal/write boundary and is safe to release locally.
            if row["state"] == "RESERVED":
                ledger.transition(reference=row["reference"], draft_id=row["draft_id"],
                                  candidate_id=row["candidate_id"], to_state="RELEASED",
                                  at_ms=now())
                results.append({"candidate_id": row["candidate_id"], "status": "ORPHAN_RESERVED_RELEASED"})
            else:
                results.append({"candidate_id": row["candidate_id"],
                                "status": "RECOVERY_ARTIFACT_MISSING"})
            continue
        artifact = _read_json(artifact_path)
        intent, plan = artifact.get("intent"), artifact.get("execution_plan")
        evidence = artifact.get("market_evidence")
        if not isinstance(intent, Mapping) or not isinstance(plan, Mapping):
            results.append({"candidate_id": row["candidate_id"], "status": "RECOVERY_ARTIFACT_INVALID"})
            continue
        position = gateway.open_position(plan["symbol"])
        if position is None and row["state"] in ("SUBMITTING", "UNKNOWN"):
            entry = execute_cpc_entry_once(
                intent=intent, plan=plan, journal=journal, gateway=gateway,
                now_ms=now(), clock=now)
            position = gateway.open_position(plan["symbol"])
            if position is None and entry.get("status") in ("CANCELED", "EXPIRED", "REJECTED"):
                guard = gateway.final_guard(intent_id=intent["intent_id"])
                if guard.get("status") == "ALLOWED":
                    _release_row_flat(ledger=ledger, row=row, guard=guard, at_ms=now())
                    results.append({"candidate_id": row["candidate_id"], "status": "RECOVERED_FLAT"})
                    continue
        if position is None and row["state"] == "OPEN":
            guard = gateway.final_guard(intent_id=intent["intent_id"])
            if guard.get("status") == "ALLOWED":
                _release_row_flat(ledger=ledger, row=row, guard=guard, at_ms=now())
                results.append({"candidate_id": row["candidate_id"], "status": "RECOVERED_CLOSED"})
                continue
        if isinstance(position, Mapping) and isinstance(evidence, Mapping):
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
                protected = {"status": "PROTECTION_FAILED",
                             "reason": protection.get("reason")}
            if protected.get("status") == "PROTECTED_OPEN":
                artifact["protection_result"] = protected
                _atomic_json(artifact_path, artifact)
                if row["state"] == "RESERVED":
                    ledger.transition(reference=row["reference"], draft_id=row["draft_id"],
                                      candidate_id=row["candidate_id"], to_state="SUBMITTING", at_ms=now())
                ledger.transition(reference=row["reference"], draft_id=row["draft_id"],
                                  candidate_id=row["candidate_id"], to_state="OPEN", at_ms=now())
                results.append({"candidate_id": row["candidate_id"], "status": "RECOVERED_PROTECTED"})
                continue
            closed = emergency_close_cpc_position_once(
                execution_plan=plan, position=position, journal=journal,
                gateway=gateway, now_ms=now())
            results.append({"candidate_id": row["candidate_id"], "status": closed.get("status")})
            continue
        results.append({"candidate_id": row["candidate_id"], "status": "RECOVERY_UNRESOLVED"})
    return results


def run_cpc_cycle(
    *, root: Path, settings: Mapping[str, Any], policy: Mapping[str, Any],
    gateway: Any, now: Callable[[], int] = _now_ms,
) -> dict[str, Any]:
    runtime = root / "research_lab" / "runtime"
    snapshot_path = runtime / "cpc_feature_snapshot.json"
    ledger = ReservationLedger(runtime / "cpc_runtime.sqlite3")
    if settings.get("environment") != DEMO_ENVIRONMENT:
        return _result("DISABLED", reason="settings_not_demo")
    if settings.get("order_submit_enabled") is not True:
        return _result("DISABLED", reason="v4_order_submit_disabled")
    if policy.get("automatic_execution_enabled") is not True:
        return _result("DISABLED", reason="cpc_demo_automatic_execution_not_enabled")
    recovery = reconcile_before_new_entry(root=root, ledger=ledger, gateway=gateway, now=now)
    remaining = ledger.active_reservations()
    if remaining:
        return _result("NO_NEW_ENTRY", reason="active_capacity_requires_reconciliation",
                       recovery=recovery,
                       active=[{"candidate_id": row["candidate_id"], "state": row["state"],
                                "symbol": row.get("symbol")} for row in remaining])
    snapshot = _read_json(snapshot_path)
    decision_time = snapshot.get("decision_time")
    decision = decide(snapshot, decision_time=decision_time,
                      last_selected=ledger.last_selected())
    if decision.get("status") != "CANDIDATE":
        return _result("WAIT", decision_status=decision.get("status"),
                       reasons=decision.get("reasons"), snapshot_id=snapshot.get("snapshot_id"))
    candidate = decision["candidate"]
    expires_at = int(decision_time) + 1 + int(policy["intent_ttl_seconds"]) * 1000
    started = now()
    if started >= expires_at:
        return _result("STALE_CANDIDATE", candidate=candidate,
                       age_ms=started - int(decision_time), expires_at_ms=expires_at)
    evidence = gateway.capture_candidate_evidence(candidate["symbol"])
    prepared_at = now()
    produced = prepare_cpc_trade_intent_from_snapshot(
        feature_snapshot=snapshot, quote=evidence["quote"], commission=evidence["commission"],
        symbol_rules=evidence["rules"], approved_policy=policy,
        reservation_ledger=ledger, now_ms=prepared_at, enabled=True)
    if produced.get("status") != "TRADE_INTENT_READY":
        return _result("REJECTED", stage=produced.get("failed_step"),
                       reason=produced.get("reason"), candidate=candidate)
    intent = produced["intent"]
    guard, execution_quote, final_evidence_timing = _capture_final_evidence(
        gateway=gateway, intent_id=intent["intent_id"], symbol=candidate["symbol"], now=now,
        max_quote_age_ms=int(policy["max_quote_age_ms"]),
        max_guard_age_ms=int(policy["max_final_guard_age_ms"]))
    plan_at = int(final_evidence_timing["captured_at_ms"])
    if guard.get("status") != "ALLOWED":
        reservation = produced["evidence"]["portfolio_reservation"]
        draft = produced["draft"]["plan"]
        ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                          candidate_id=draft["candidate_id"], to_state="RELEASED",
                          at_ms=plan_at)
        return _result("REJECTED", stage="final_guard", reasons=guard.get("reasons"),
                       candidate=candidate)
    execution_policy = {
        "status": "APPROVED", "environment": DEMO_ENVIRONMENT,
        "entry_execution_model": policy["entry_execution_model"],
        "leverage": policy["leverage"], "margin_type": policy["margin_type"],
        "max_quote_age_ms": policy["max_quote_age_ms"],
        "max_final_guard_age_ms": policy["max_final_guard_age_ms"],
        "max_entry_adverse_band_bp": policy["max_entry_adverse_band_bp"],
        "max_demo_spread_bp": policy["max_demo_spread_bp"],
    }
    planned = prepare_cpc_execution_plan(
        intent=intent, quote=execution_quote, rules=evidence["rules"],
        execution_policy=execution_policy, final_guard=guard, now_ms=plan_at)
    if planned.get("status") != "EXECUTION_PLAN_READY":
        reservation = produced["evidence"]["portfolio_reservation"]
        draft = produced["draft"]["plan"]
        ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                          candidate_id=draft["candidate_id"], to_state="RELEASED", at_ms=plan_at)
        return _result("REJECTED", stage="execution_plan", reason=planned.get("reason"),
                       candidate=candidate, final_evidence_timing=final_evidence_timing)
    plan = planned["plan"]
    artifact = {"schema_version": "CPCRuntimeArtifactV1", "candidate": candidate,
                "intent": intent, "execution_plan": plan, "producer": produced,
                "market_evidence": evidence, "execution_quote": execution_quote,
                "final_guard": guard, "final_evidence_timing": final_evidence_timing,
                "prepared_at_ms": plan_at}
    artifact_path = runtime / "cpc_artifacts" / f"{candidate['candidate_id']}.json"
    _atomic_json(artifact_path, artifact)
    reservation = produced["evidence"]["portfolio_reservation"]
    draft = produced["draft"]["plan"]
    ledger.accept_selection(
        candidate_id=draft["candidate_id"], symbol=draft["symbol"],
        decision_time_ms=draft["decision_time"], accepted_at_ms=plan_at,
        reservation_reference=reservation["reference"])
    ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                      candidate_id=draft["candidate_id"], to_state="SUBMITTING", at_ms=plan_at)
    journal = CPCExecutionJournal(runtime / "cpc_execution_events.jsonl")
    entry = execute_cpc_entry_once(
        intent=intent, plan=plan, journal=journal, gateway=gateway,
        now_ms=now(), clock=now)
    if entry.get("status") in ("CANCELED", "EXPIRED", "REJECTED", "PREPARE_FAILED"):
        flat = gateway.final_guard(intent_id=intent["intent_id"])
        if flat.get("status") == "ALLOWED":
            _release_flat(ledger=ledger, produced=produced, guard=flat, at_ms=now())
        else:
            ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                              candidate_id=draft["candidate_id"], to_state="UNKNOWN", at_ms=now())
        return _result(entry.get("status"), candidate=candidate, entry=entry,
                       artifact=artifact_path.as_posix())
    if entry.get("status") == "OUTCOME_UNKNOWN":
        ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                          candidate_id=draft["candidate_id"], to_state="UNKNOWN", at_ms=now())
        return _result("OUTCOME_UNKNOWN", candidate=candidate, entry=entry,
                       artifact=artifact_path.as_posix())
    if entry.get("status") not in ("FILLED", "PARTIALLY_FILLED"):
        return _result("WAIT", candidate=candidate, entry=entry,
                       artifact=artifact_path.as_posix())
    position = gateway.open_position(plan["symbol"])
    if not isinstance(position, Mapping):
        ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                          candidate_id=draft["candidate_id"], to_state="UNKNOWN", at_ms=now())
        return _result("OUTCOME_UNKNOWN", reason="filled_position_not_visible",
                       candidate=candidate, entry=entry, artifact=artifact_path.as_posix())
    protection = prepare_cpc_protection_plan(
        execution_plan=plan, position=position, rules=evidence["rules"],
        mark_price=gateway.mark_price(plan["symbol"]), now_ms=now())
    if protection.get("status") == "PROTECTION_PLAN_READY":
        artifact["protection_plan"] = protection["plan"]
        _atomic_json(artifact_path, artifact)
        protected = protect_cpc_position_once(
            execution_plan=plan, protection_plan=protection["plan"], journal=journal,
            gateway=gateway, now_ms=now())
    else:
        protected = {"status": "PROTECTION_FAILED", "reason": protection.get("reason")}
    if protected.get("status") == "PROTECTED_OPEN":
        artifact["protection_result"] = protected
        _atomic_json(artifact_path, artifact)
        ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                          candidate_id=draft["candidate_id"], to_state="OPEN", at_ms=now())
        return _result("PROTECTED_OPEN", candidate=candidate, entry=entry,
                       protection=protected, artifact=artifact_path.as_posix())
    closed = emergency_close_cpc_position_once(
        execution_plan=plan, position=position, journal=journal, gateway=gateway, now_ms=now())
    if closed.get("status") == "CLOSED":
        flat = gateway.final_guard(intent_id=intent["intent_id"])
        if flat.get("status") == "ALLOWED":
            _release_flat(ledger=ledger, produced=produced, guard=flat, at_ms=now())
            return _result("EMERGENCY_CLOSED", candidate=candidate, entry=entry,
                           protection=protected, close=closed, artifact=artifact_path.as_posix())
    ledger.transition(reference=reservation["reference"], draft_id=draft["draft_id"],
                      candidate_id=draft["candidate_id"], to_state="UNKNOWN", at_ms=now())
    return _result("PROTECTION_FAILED_OUTCOME_UNKNOWN", candidate=candidate,
                   entry=entry, protection=protected, close=closed,
                   artifact=artifact_path.as_posix())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--settings", type=Path,
                        default=Path("execution_layer_v4/config/settings.json"))
    parser.add_argument("--policy", type=Path,
                        default=Path("research_lab/config/cpc_demo_test_policy.json"))
    args = parser.parse_args()
    root = args.root.resolve()
    settings = _read_json(root / args.settings)
    policy = _read_json(root / args.policy)
    gateway = build_cpc_v4_gateway(settings)
    try:
        result = run_cpc_cycle(root=root, settings=settings, policy=policy, gateway=gateway)
    except Exception as exc:
        result = _result("UNAVAILABLE", reason=f"{type(exc).__name__}:{exc}")
    _atomic_json(root / "research_lab/runtime/cpc_runtime_status.json", result)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result["status"] not in {
        "UNAVAILABLE", "OUTCOME_UNKNOWN", "PROTECTION_FAILED_OUTCOME_UNKNOWN"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

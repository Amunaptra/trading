#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "runtime"
ACTIVE_WINDOW_SECONDS = 20 * 60


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def read_jsonl_tail(path: Path, max_lines: int = 200) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            tail = handle.readlines()[-max_lines:]
    except Exception:
        return []
    for line in tail:
        try:
            item = json.loads(line)
        except Exception:
            continue
        if isinstance(item, dict):
            rows.append(item)
    return rows


def file_age_seconds(path: Path) -> float | None:
    try:
        return max(0.0, time.time() - path.stat().st_mtime)
    except Exception:
        return None


def parse_dt(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        text = str(value)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def age_from_iso(value: Any) -> float | None:
    dt = parse_dt(value)
    if not dt:
        return None
    return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())


def row_age_seconds(row: dict[str, Any]) -> float | None:
    return age_from_iso(
        row.get("event_at")
        or row.get("updated_at")
        or row.get("created_at")
        or row.get("ts")
    )


def row_dt(row: dict[str, Any]) -> datetime | None:
    return parse_dt(
        row.get("event_at")
        or row.get("updated_at")
        or row.get("created_at")
        or row.get("ts")
    )


def is_active_row(row: dict[str, Any], *, default: bool = False) -> bool:
    age = row_age_seconds(row)
    if age is None:
        return default
    return age <= ACTIVE_WINDOW_SECONDS


def nested_get(mapping: dict[str, Any], *keys: str) -> Any:
    cur: Any = mapping
    for key in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def current_cycle_floor(*docs: dict[str, Any]) -> datetime | None:
    stamps: list[datetime] = []
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        dt = parse_dt(doc.get("updated_at") or doc.get("generated_at") or doc.get("created_at"))
        if dt:
            stamps.append(dt)
    if not stamps:
        return None
    # Quality events are emitted during submit and may lag the submit snapshot by a few
    # seconds. Keep a small grace window, but do not let the previous 5m cycle pollute
    # the current health view.
    return datetime.fromtimestamp(max(dt.timestamp() for dt in stamps) - 90, timezone.utc)


def classify_reason(reason: Any) -> dict[str, str]:
    raw = str(reason or "unknown").strip() or "unknown"
    key = raw.lower()

    if any(x in key for x in ("chronos_direction_mismatch", "forecast_conflict")):
        return {
            "family": "system_reject",
            "owner": "chronos",
            "severity": "critical",
            "reason": raw,
            "fix_hint": "Chronos/forecast consensus exists but does not align with the signal side.",
        }
    if any(x in key for x in ("chronos", "forecast_missing", "forecast_state_missing")):
        return {
            "family": "system_reject",
            "owner": "chronos",
            "severity": "critical",
            "reason": raw,
            "fix_hint": "Chronos/forecast consensus is missing from the signal contract.",
        }
    if any(x in key for x in ("source_candle_phase_expired", "signal_stale", "source_stale", "cache_age")):
        return {
            "family": "system_reject",
            "owner": "signal_layer",
            "severity": "warn",
            "reason": raw,
            "fix_hint": "Signal timing/source freshness contract should be checked.",
        }
    if any(x in key for x in ("orderbook", "binance", "read_timeout", "api", "http", "exchange")):
        return {
            "family": "pipeline_fault",
            "owner": "binance",
            "severity": "critical",
            "reason": raw,
            "fix_hint": "Exchange read/submit path failed or timed out.",
        }
    if any(x in key for x in ("insufficient_margin", "margin is insufficient", "account_margin_capacity")):
        return {
            "family": "system_reject",
            "owner": "execution_v4",
            "severity": "warn",
            "reason": raw,
            "fix_hint": "Account margin capacity is not enough for another entry at the configured notional/leverage.",
        }
    if any(x in key for x in ("missing_stop", "missing_tp", "unprotected", "stale_lifecycle", "open_unprotected")):
        return {
            "family": "pipeline_fault",
            "owner": "execution_v4",
            "severity": "critical",
            "reason": raw,
            "fix_hint": "Protection/lifecycle state is incomplete.",
        }
    if any(x in key for x in ("duplicate_prior", "pending_entry", "already_open", "open_position")):
        return {
            "family": "system_reject",
            "owner": "execution_v4",
            "severity": "warn",
            "reason": raw,
            "fix_hint": "Deduplication/open-position guard blocked submit; inspect prior intent/order state.",
        }
    if any(x in key for x in ("slippage", "marketable_limit", "spread", "depth_impact", "cooldown")):
        return {
            "family": "market_reject",
            "owner": "execution_v4",
            "severity": "normal",
            "reason": raw,
            "fix_hint": "Market/execution quality guard blocked the candidate.",
        }
    if any(x in key for x in ("quality", "qg_", "engine_block", "long_quality", "policy", "tp1_pct")):
        return {
            "family": "market_reject",
            "owner": "execution_v4",
            "severity": "normal",
            "reason": raw,
            "fix_hint": "Strategy/policy quality rule rejected the candidate.",
        }
    return {
        "family": "system_reject",
        "owner": "unknown",
        "severity": "warn",
        "reason": raw,
        "fix_hint": "Unclassified reject reason; add a diagnostic mapping.",
    }


def add_blocker(items: list[dict[str, Any]], source: str, row: dict[str, Any], reason: Any, extra: dict[str, Any] | None = None) -> None:
    cls = classify_reason(reason)
    items.append({
        **cls,
        "source": source,
        "symbol": row.get("symbol"),
        "engine": row.get("engine"),
        "timeframe": row.get("timeframe"),
        "side": row.get("side"),
        "stage": row.get("stage"),
        "state": row.get("state"),
        "event_at": row.get("event_at") or row.get("updated_at"),
        "plan_hash": row.get("plan_hash") or row.get("source_plan_hash"),
        "extra": extra or {},
    })


def infer_submit_failure_reason(row: dict[str, Any]) -> str:
    reason = row.get("reason")
    if reason:
        return str(reason)
    response = row.get("response") if isinstance(row.get("response"), dict) else {}
    error = response.get("error") if isinstance(response.get("error"), dict) else {}
    code = error.get("code")
    msg = str(error.get("msg") or error.get("message") or error.get("raw") or "").lower()
    if code == -2019 or "margin is insufficient" in msg:
        return "submit_failed_insufficient_margin"
    if code == -1003 or "too many requests" in msg:
        return "submit_failed_exchange_rate_limited"
    if code == -1021 or "recvwindow" in msg or "timestamp" in msg:
        return "submit_failed_exchange_time_sync"
    if code is not None:
        return f"submit_failed_binance_{code}"
    return "submit_failed_without_reason"


def chronos_observation(row: dict[str, Any]) -> dict[str, Any]:
    source_plan = row.get("source_plan") if isinstance(row.get("source_plan"), dict) else {}
    source_signal = source_plan.get("source_signal") if isinstance(source_plan.get("source_signal"), dict) else {}
    contract = row.get("chronos_consensus") if isinstance(row.get("chronos_consensus"), dict) else {}
    direction = (
        contract.get("decision")
        or contract.get("direction")
        or row.get("forecast_direction")
        or source_plan.get("forecast_direction")
        or source_signal.get("forecast_direction")
    )
    state = (
        contract.get("state")
        or row.get("forecast_state")
        or source_plan.get("forecast_state")
        or source_signal.get("forecast_state")
    )
    updated_at = (
        contract.get("source_updated_at")
        or row.get("forecast_source_updated_at")
        or source_plan.get("forecast_source_updated_at")
        or source_signal.get("forecast_source_updated_at")
    )
    side = str(row.get("side") or "").lower()
    available = bool(contract.get("available")) or (bool(state) and str(state).lower() != "missing")
    aligned = (
        contract.get("side_aligned")
        if contract.get("side_aligned") is not None
        else available and str(direction or "").lower() == side
    )
    conflict = bool(
        contract.get("conflict")
        if contract.get("conflict") is not None
        else row.get("forecast_conflict", source_plan.get("forecast_conflict", source_signal.get("forecast_conflict", False)))
    )
    return {
        "source": "chronos_consensus" if contract else "forecast_fields",
        "available": available,
        "state": state,
        "direction": direction,
        "alignment": (
            contract.get("alignment")
            or row.get("forecast_alignment")
            or source_plan.get("forecast_alignment")
            or source_signal.get("forecast_alignment")
        ),
        "confidence": (
            contract.get("confidence")
            if contract.get("confidence") is not None
            else row.get("forecast_confidence", source_plan.get("forecast_confidence", source_signal.get("forecast_confidence")))
        ),
        "score": (
            contract.get("score")
            if contract.get("score") is not None
            else row.get("forecast_score", source_plan.get("forecast_score", source_signal.get("forecast_score")))
        ),
        "conflict": conflict,
        "source_updated_at": updated_at,
        "age_seconds": age_from_iso(updated_at),
        "side_aligned": aligned,
        "hard_gate": bool(contract.get("hard_gate", False)),
        "mode": contract.get("mode"),
        "note": contract.get("note") or "Diagnostic proxy for Chronos consensus; V4 does not rerun Chronos here.",
    }


def compact_candidate(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": row.get("symbol"),
        "engine": row.get("engine"),
        "timeframe": row.get("timeframe"),
        "side": row.get("side"),
        "entry_type": row.get("entry_type"),
        "entry_price": row.get("entry_price") or row.get("entry"),
        "mark": row.get("current_mark_price"),
        "drift_pct": row.get("entry_adverse_drift_pct"),
        "reasons": row.get("reasons") or [],
        "chronos": chronos_observation(row),
    }


def should_block_on_chronos(obs: dict[str, Any]) -> bool:
    if not obs:
        return False
    if obs.get("hard_gate") is True:
        return True
    mode = str(obs.get("mode") or "").lower()
    return mode not in {"", "observe_only"}


def build_snapshot() -> dict[str, Any]:
    chronos_audit_path = RUNTIME / "chronos_contract_audit.json"
    chronos_audit_refresh_error = None
    audit_script = ROOT / "build_chronos_contract_audit_once.py"
    if audit_script.exists():
        try:
            proc = subprocess.run(
                ["python3", str(audit_script)],
                cwd=str(ROOT),
                text=True,
                capture_output=True,
                timeout=8,
            )
            if proc.returncode != 0:
                chronos_audit_refresh_error = {
                    "error": "chronos_contract_audit_failed",
                    "returncode": proc.returncode,
                    "stderr": proc.stderr[-1200:],
                }
        except subprocess.TimeoutExpired:
            chronos_audit_refresh_error = {"error": "chronos_contract_audit_timeout", "timeout_seconds": 8}
        except Exception as exc:
            chronos_audit_refresh_error = {"error": "chronos_contract_audit_exception", "message": str(exc)}
    chronos_audit = read_json(chronos_audit_path, {})

    candidates_doc = read_json(RUNTIME / "execution_candidates.json", {})
    submit_doc = read_json(RUNTIME / "entry_submit_result.json", {})
    sanitized_doc = read_json(RUNTIME / "sanitized_plans.json", {})
    decision_path = RUNTIME / "latest_execution_decision_events.json"
    dispositions_path = RUNTIME / "latest_tradeable_plan_dispositions.json"
    decision_doc = read_json(decision_path, {})
    dispositions_doc = read_json(dispositions_path, {})
    lifecycle_doc = read_json(RUNTIME / "lifecycle_reconcile.json", {})
    quality_tail = read_jsonl_tail(RUNTIME / "execution_quality_events.jsonl", 80)
    cycle_floor = current_cycle_floor(candidates_doc, submit_doc)
    ignored_stale_sources: dict[str, dict[str, Any]] = {}
    decision_file_age = file_age_seconds(decision_path)
    disposition_file_age = file_age_seconds(dispositions_path)
    if decision_file_age is None or decision_file_age > ACTIVE_WINDOW_SECONDS:
        ignored_stale_sources["latest_execution_decision_events.json"] = {
            "age_seconds": decision_file_age,
            "max_age_seconds": ACTIVE_WINDOW_SECONDS,
            "reason": "stale_source_ignored",
        }
        decision_doc = {}
    if disposition_file_age is None or disposition_file_age > ACTIVE_WINDOW_SECONDS:
        ignored_stale_sources["latest_tradeable_plan_dispositions.json"] = {
            "age_seconds": disposition_file_age,
            "max_age_seconds": ACTIVE_WINDOW_SECONDS,
            "reason": "stale_source_ignored",
        }
        dispositions_doc = {}

    blockers: list[dict[str, Any]] = []
    candidates = candidates_doc.get("candidates") if isinstance(candidates_doc.get("candidates"), list) else []
    sanitizer_rejected = sanitized_doc.get("shadow_only_plans") if isinstance(sanitized_doc.get("shadow_only_plans"), list) else []
    decisions = decision_doc.get("events") if isinstance(decision_doc.get("events"), list) else []
    dispositions = dispositions_doc.get("dispositions") if isinstance(dispositions_doc.get("dispositions"), list) else []
    submissions = submit_doc.get("submissions") if isinstance(submit_doc.get("submissions"), list) else []
    skipped = submit_doc.get("skipped") if isinstance(submit_doc.get("skipped"), list) else []

    for row in decisions[-80:]:
        if not is_active_row(row):
            continue
        if str(row.get("state") or "").upper() == "REJECTED":
            reasons = row.get("reasons") or ["rejected_without_reason"]
            for reason in reasons:
                add_blocker(blockers, "latest_execution_decision_events", row, reason)
        obs = chronos_observation(row)
        if should_block_on_chronos(obs) and not obs["available"]:
            add_blocker(blockers, "latest_execution_decision_events", row, "forecast_missing", {"chronos": obs})
        elif should_block_on_chronos(obs) and (obs["conflict"] or not obs["side_aligned"]):
            add_blocker(blockers, "latest_execution_decision_events", row, "chronos_direction_mismatch", {"chronos": obs})

    for row in dispositions[-80:]:
        if not is_active_row(row):
            continue
        if str(row.get("state") or "").upper() == "REJECTED":
            for reason in row.get("reasons") or ["rejected_without_reason"]:
                add_blocker(blockers, "latest_tradeable_plan_dispositions", row, reason)

    for row in skipped:
        if not is_active_row(row, default=True):
            continue
        add_blocker(blockers, "entry_submit_result", row, row.get("reason") or "submit_skipped_without_reason", {
            "guard": row.get("pre_submit_market_quality_guard"),
            "duplicate_guard": row.get("duplicate_guard"),
        })

    for row in submissions:
        if row.get("submitted"):
            continue
        if not is_active_row(row, default=True):
            continue
        add_blocker(blockers, "entry_submit_result", row, infer_submit_failure_reason(row), {
            "failure_class": row.get("failure_class"),
            "response": row.get("response"),
            "submit_latency_ms": row.get("submit_latency_ms"),
        })

    sanitized_file_age = file_age_seconds(RUNTIME / "sanitized_plans.json")
    if sanitized_file_age is not None and sanitized_file_age <= ACTIVE_WINDOW_SECONDS:
        for row in sanitizer_rejected:
            reason = row.get("v4_block_reason")
            if not reason:
                continue
            add_blocker(blockers, "sanitized_plans", row, reason, {
                "quality_score": row.get("quality_score"),
                "risk_pct": row.get("risk_pct"),
                "tp1_pct": row.get("tp1_pct"),
                "tp2_pct": row.get("tp2_pct"),
                "tp1_r": row.get("tp1_r"),
                "tp2_r": row.get("tp2_r"),
                "sanitizer_version": row.get("sanitizer_version") or row.get("pro_scalp_sanitizer_version"),
            })

    for row in quality_tail:
        if not is_active_row(row, default=True):
            continue
        dt = row_dt(row)
        if cycle_floor and dt and dt < cycle_floor:
            continue
        if str(row.get("event") or "").endswith("blocked"):
            add_blocker(blockers, "execution_quality_events_tail", row, row.get("reason") or row.get("event"))

    for pos in lifecycle_doc.get("positions") or []:
        state = str(pos.get("state") or "")
        if state in {"OPEN_UNPROTECTED", "EMERGENCY_STOP_ONLY"}:
            for reason in pos.get("state_reasons") or [state]:
                add_blocker(blockers, "lifecycle_reconcile", pos, reason)

    family_counts = Counter(item["family"] for item in blockers)
    owner_counts = Counter(item["owner"] for item in blockers)
    severity_counts = Counter(item["severity"] for item in blockers)
    reason_groups: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for item in blockers:
        key = (item["family"], item["owner"], item["severity"], item["reason"])
        group = reason_groups.setdefault(key, {
            "family": item["family"],
            "owner": item["owner"],
            "severity": item["severity"],
            "reason": item["reason"],
            "fix_hint": item["fix_hint"],
            "count": 0,
            "examples": [],
        })
        group["count"] += 1
        if len(group["examples"]) < 5:
            group["examples"].append({
                "symbol": item.get("symbol"),
                "engine": item.get("engine"),
                "timeframe": item.get("timeframe"),
                "side": item.get("side"),
                "source": item.get("source"),
            })

    top_blockers = sorted(reason_groups.values(), key=lambda r: (r["severity"] != "critical", -r["count"], r["reason"]))[:12]
    pipeline_faults = [b for b in blockers if b["family"] == "pipeline_fault"]
    system_rejects = [b for b in blockers if b["family"] == "system_reject"]
    market_rejects = [b for b in blockers if b["family"] == "market_reject"]

    status = "ok"
    if pipeline_faults:
        status = "critical"
    elif system_rejects:
        status = "warn"

    files = []
    for name in [
        "execution_candidates.json",
        "entry_submit_result.json",
        "latest_execution_decision_events.json",
        "latest_tradeable_plan_dispositions.json",
        "lifecycle_reconcile.json",
        "execution_quality_events.jsonl",
    ]:
        path = RUNTIME / name
        files.append({
            "name": name,
            "exists": path.exists(),
            "age_seconds": file_age_seconds(path),
            "size_bytes": path.stat().st_size if path.exists() else None,
        })

    return {
        "schema_version": "v4_decision_flow_snapshot_v1",
        "updated_at": utc_now(),
        "status": status,
        "summary": {
            "candidate_count": len(candidates),
            "decision_event_count": len(decisions),
            "disposition_count": len(dispositions),
            "sanitizer_reject_count": sum(1 for row in sanitizer_rejected if row.get("v4_block_reason")),
            "submit_status": submit_doc.get("status"),
            "submitted": submit_doc.get("submitted"),
            "submitted_count": submit_doc.get("submitted_count"),
            "skipped_count": submit_doc.get("skipped_count"),
            "submit_failed_count": sum(1 for row in submissions if not row.get("submitted")),
            "open_position_count": lifecycle_doc.get("open_position_count"),
            "open_order_count": lifecycle_doc.get("open_order_count"),
            "market_reject_count": len(market_rejects),
            "system_reject_count": len(system_rejects),
            "pipeline_fault_count": len(pipeline_faults),
            "critical_count": severity_counts.get("critical", 0),
            "warn_count": severity_counts.get("warn", 0),
            "ignored_stale_source_count": len(ignored_stale_sources),
        },
        "counts": {
            "by_family": dict(family_counts),
            "by_owner": dict(owner_counts),
            "by_severity": dict(severity_counts),
        },
        "top_blockers": top_blockers,
        "recent_candidates": [compact_candidate(row) for row in candidates[:20]],
        "recent_blockers": blockers[-80:],
        "files": files,
        "chronos_contract": {
            "status": chronos_audit.get("status"),
            "updated_at": chronos_audit.get("updated_at"),
            "summary": chronos_audit.get("summary", {}),
            "refresh_error": chronos_audit_refresh_error,
        },
        "sources": {
            "runtime_dir": str(RUNTIME),
            "current_cycle_floor": cycle_floor.isoformat() if cycle_floor else None,
            "ignored_stale_sources": ignored_stale_sources,
            "sanitized_plans_age_seconds": sanitized_file_age,
            "note": "Read-only diagnostic snapshot. It does not change V4 execution behavior.",
        },
    }


def main() -> int:
    snapshot = build_snapshot()
    out = RUNTIME / "decision_flow_snapshot.json"
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(out)
    print(json.dumps(snapshot, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

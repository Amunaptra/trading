"""Local-only V2 cohort evaluator for immutable EXPLOSION V1 evidence.

This module intentionally has no exchange, HTTP, socket, LiveSources or Binance
dependency.  It reads already-frozen V1 hypothesis/outcome ledgers and writes a
bounded read model.  It cannot create signals, candidates, plans or orders.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping


CONFIG_RELATIVE = Path("research_lab/config/cpc_explosion_v2_cohort_v1.json")
LATEST_RELATIVE = Path("research_lab/runtime/cpc_explosion_v2_cohort_latest.json")
HYPOTHESES_RELATIVE = Path("data_lake/research/cpc_explosion_target_path_v1/hypotheses")
OUTCOMES_RELATIVE = Path("data_lake/research/cpc_explosion_target_path_v1/outcomes")

SCHEMA = "CPCExplosionV2CohortLatestV1"
TARGET = "OBSERVED_TARGET_FIRST_AFTER_PREFIX"
STOP = "OBSERVED_STOP_FIRST_AFTER_PREFIX"
DECIDED = {TARGET, STOP}
AUTHORITY = {
    "runtime_authority": "NONE",
    "execution_authority": "NONE",
    "eligible_for_execution": False,
    "research_only": True,
    "additional_exchange_requests": 0,
}


def _canonical_hash(data: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load_config(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "schema_version", "runtime_authority", "execution_authority", "enabled",
        "activation_cutoff_ms", "source_geometry", "cost_stress_total_bps",
        "minimum_risk_bps", "summary_window_days",
    }
    if not required.issubset(data):
        raise ValueError(f"missing_config_keys:{sorted(required - set(data))}")
    if data["schema_version"] != "CPCExplosionV2CohortConfigV1":
        raise ValueError("invalid_schema_version")
    if data["runtime_authority"] != "NONE" or data["execution_authority"] != "NONE":
        raise ValueError("authority_must_be_none")
    if type(data["activation_cutoff_ms"]) is not int or data["activation_cutoff_ms"] <= 0:
        raise ValueError("invalid_activation_cutoff_ms")
    for key in ("cost_stress_total_bps", "minimum_risk_bps"):
        if not isinstance(data[key], (int, float)) or not math.isfinite(data[key]) or data[key] < 0:
            raise ValueError(f"invalid_{key}")
    if type(data["summary_window_days"]) is not int or not 1 <= data["summary_window_days"] <= 30:
        raise ValueError("invalid_summary_window_days")
    result = dict(data)
    result["config_sha256"] = _canonical_hash(data)
    return result


def _read_unique(directory: Path, key: str) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    if not directory.is_dir():
        return rows
    for path in sorted(directory.glob("date=*.jsonl")):
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                identity = row.get(key)
                if isinstance(identity, str) and identity and identity not in rows:
                    rows[identity] = row
    return rows


def _number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _risk_bps(hypothesis: Mapping[str, Any]) -> float | None:
    entry = _number((hypothesis.get("entry") or {}).get("price"))
    distance = _number((hypothesis.get("risk") or {}).get("r_distance"))
    if entry is None or entry <= 0 or distance is None or distance < 0:
        return None
    return distance / entry * 10_000.0


def classify(hypothesis: Mapping[str, Any], cfg: Mapping[str, Any]) -> dict[str, Any]:
    opening = hypothesis.get("opening_observation") or {}
    risk = opening.get("late_entry_risk")
    decision_time = opening.get("decision_time")
    scope = "FORWARD_FROZEN" if type(decision_time) is int and decision_time >= cfg["activation_cutoff_ms"] else "HISTORICAL_DIAGNOSTIC"
    rbps = _risk_bps(hypothesis)
    cost_viable = rbps is not None and rbps >= cfg["minimum_risk_bps"]
    if risk == "FRESH":
        role = "FRESH_DETECTION_COST_VIABLE" if cost_viable else "FRESH_DETECTION_COST_INELIGIBLE"
        semantics = "DETECTION_ONLY"
    elif risk == "EXTENDED":
        role = "EXTENDED_CONFIRMATION_COST_VIABLE" if cost_viable else "EXTENDED_CONFIRMATION_COST_INELIGIBLE"
        semantics = "CONFIRMATION_EVIDENCE"
    elif risk == "MATURE":
        role = "MATURE_NEGATIVE_CONTROL"
        semantics = "NEGATIVE_CONTROL_ONLY"
    else:
        role = "UNKNOWN_CONTROL"
        semantics = "UNCLASSIFIED"
    return {
        "scope": scope,
        "role": role,
        "semantics": semantics,
        "late_entry_risk": risk if risk in {"FRESH", "EXTENDED", "MATURE"} else "UNKNOWN",
        "risk_bps": rbps,
        "cost_viable": cost_viable,
        "included_in_entry_plan_verdict": False,
        "reason": "V2 observes detection/confirmation cohorts; no causal entry transition or execution permission is claimed",
    }


def _empty_bucket() -> dict[str, Any]:
    return {
        "hypotheses": 0, "open_or_nondecided": 0, "decided": 0,
        "target_first": 0, "stop_first": 0, "gross_sum_r": 0.0,
        "cost_stress_sum_r": 0.0, "cost_ready_n": 0, "decision_boundaries": set(),
    }


def _finish(bucket: dict[str, Any]) -> dict[str, Any]:
    result = dict(bucket)
    boundaries = result.pop("decision_boundaries")
    gross_sum = result.pop("gross_sum_r")
    cost_stress_sum = result.pop("cost_stress_sum_r")
    n = result["decided"]
    result["decision_boundaries"] = len(boundaries)
    result["target_first_rate"] = result["target_first"] / n if n else None
    result["gross_expectancy_r"] = gross_sum / n if n else None
    result["cost_stress_expectancy_r"] = (
        cost_stress_sum / result["cost_ready_n"] if result["cost_ready_n"] else None
    )
    return result


def summarize(hypotheses: Iterable[Mapping[str, Any]], outcomes: Mapping[str, Mapping[str, Any]],
              cfg: Mapping[str, Any], now_ms: int) -> dict[str, Any]:
    cutoff = now_ms - cfg["summary_window_days"] * 86_400_000
    buckets: dict[tuple[str, str, str], dict[str, Any]] = defaultdict(_empty_bucket)
    totals = {"read": 0, "eligible": 0, "window": 0}
    for hypothesis in hypotheses:
        totals["read"] += 1
        if hypothesis.get("cohort") != "ELIGIBLE":
            continue
        totals["eligible"] += 1
        opening = hypothesis.get("opening_observation") or {}
        decision_time = opening.get("decision_time")
        if type(decision_time) is not int or decision_time < cutoff:
            continue
        totals["window"] += 1
        assignment = classify(hypothesis, cfg)
        direction = hypothesis.get("direction") if hypothesis.get("direction") in {"long", "short"} else "unknown"
        keys = [
            (assignment["scope"], assignment["role"], "all"),
            (assignment["scope"], assignment["role"], direction),
        ]
        outcome = outcomes.get(str(hypothesis.get("hypothesis_id")))
        for key in keys:
            bucket = buckets[key]
            bucket["hypotheses"] += 1
            bucket["decision_boundaries"].add(decision_time)
            if not outcome or outcome.get("state") not in DECIDED:
                bucket["open_or_nondecided"] += 1
                continue
            gross = _number(outcome.get("realized_r_gross"))
            if gross is None:
                bucket["open_or_nondecided"] += 1
                continue
            bucket["decided"] += 1
            bucket["target_first" if outcome["state"] == TARGET else "stop_first"] += 1
            bucket["gross_sum_r"] += gross
            rbps = assignment["risk_bps"]
            if rbps is not None and rbps > 0:
                bucket["cost_ready_n"] += 1
                bucket["cost_stress_sum_r"] += gross - cfg["cost_stress_total_bps"] / rbps
    structured: dict[str, Any] = {}
    for (scope, role, direction), bucket in sorted(buckets.items()):
        structured.setdefault(scope, {}).setdefault(role, {})[direction] = _finish(bucket)
    return {"source_counts": totals, "cohorts": structured}


def _atomic_write(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def run(root: Path, *, now_ms: int, config_path: Path | None = None,
        output_path: Path | None = None) -> dict[str, Any]:
    root = Path(root)
    cfg = load_config(Path(config_path) if config_path else root / CONFIG_RELATIVE)
    destination = Path(output_path) if output_path else root / LATEST_RELATIVE
    base = {
        "schema_version": SCHEMA,
        **AUTHORITY,
        "config_sha256": cfg["config_sha256"],
        "activation_cutoff_ms": cfg["activation_cutoff_ms"],
        "updated_at_ms": now_ms,
        "source_contract": {
            "hypotheses": str(HYPOTHESES_RELATIVE),
            "outcomes": str(OUTCOMES_RELATIVE),
            "geometry": cfg["source_geometry"],
            "network_access": "NONE",
            "new_bbo_requests": 0,
            "new_kline_requests": 0,
        },
        "experiment_contract": {
            "fresh": "DETECTION_ONLY",
            "extended": "CONFIRMATION_EVIDENCE",
            "mature": "NEGATIVE_CONTROL_ONLY",
            "minimum_risk_bps": cfg["minimum_risk_bps"],
            "cost_stress_total_bps": cfg["cost_stress_total_bps"],
            "historical_rows": "DIAGNOSTIC_ONLY",
            "forward_rows": "FROZEN_FROM_ACTIVATION_CUTOFF",
        },
    }
    if not cfg["enabled"]:
        payload = {**base, "health_state": "DISABLED", "source_counts": {}, "cohorts": {}}
        _atomic_write(destination, payload)
        return payload
    hypotheses = _read_unique(root / HYPOTHESES_RELATIVE, "hypothesis_id")
    outcomes = _read_unique(root / OUTCOMES_RELATIVE, "hypothesis_id")
    result = summarize(hypotheses.values(), outcomes, cfg, now_ms)
    payload = {**base, "health_state": "HEALTHY", **result}
    _atomic_write(destination, payload)
    return payload

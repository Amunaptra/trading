"""Local-only, zero-network experiment matrix over frozen EXPLOSION V1 evidence.

Extends `cpc_explosion_v2_cohort.py` (ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007)
without modifying it. This module re-reads the same already-frozen V1
hypothesis/outcome ledgers once per run and evaluates a small, pre-registered,
versioned set of classification-time parameter candidates side by side. It
has no exchange, HTTP, socket or Binance dependency, cannot create signals,
candidates, plans or orders, and never writes to any path that
`cpc_explosion_v2_cohort.py` reads or writes.
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import cpc_explosion_v2_cohort as _cohort
from .cpc_explosion_v2_statistics import clustered_bootstrap, time_blocks_six, wilson

CONFIG_RELATIVE = Path("research_lab/config/cpc_explosion_v2_experiments_v1.json")
OUTPUT_DIR_RELATIVE = Path("research_lab/runtime/cpc_explosion_v2_experiments")
INDEX_NAME = "index_latest.json"

SCHEMA = "CPCExplosionV2ExperimentLatestV1"
INDEX_SCHEMA = "CPCExplosionV2ExperimentsIndexV1"

# FRESH/EXTENDED are the only roles eligible for a winning label (ADR-007 point 1/3).
ROLES_WITH_GATES = ("FRESH", "EXTENDED")
# "all" (pooled) is always diagnostic-only (ADR-007 point 3); only long/short can win.
DIRECTIONS_WITH_GATES = ("long", "short")
ALL_ROLES = ("FRESH", "EXTENDED", "MATURE", "UNKNOWN")
ALL_DIRECTIONS = ("all", "long", "short")

AUTHORITY = {
    "runtime_authority": "NONE",
    "execution_authority": "NONE",
    "eligible_for_execution": False,
    "research_only": True,
    "additional_exchange_requests": 0,
    "network_access": "NONE",
    "new_bbo_requests": 0,
    "new_kline_requests": 0,
}


def load_manifest(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    required = {"schema_version", "runtime_authority", "execution_authority", "enabled",
                "selection_gates", "candidates"}
    if not required.issubset(data):
        raise ValueError(f"missing_manifest_keys:{sorted(required - set(data))}")
    if data["schema_version"] != "CPCExplosionV2ExperimentsConfigV1":
        raise ValueError("invalid_schema_version")
    if data["runtime_authority"] != "NONE" or data["execution_authority"] != "NONE":
        raise ValueError("authority_must_be_none")

    gates = data["selection_gates"]
    gate_required = {"min_decision_boundaries", "min_forward_span_hours", "chronological_blocks",
                      "max_negative_blocks", "bootstrap_resamples", "bootstrap_confidence"}
    if not gate_required.issubset(gates):
        raise ValueError(f"missing_gate_keys:{sorted(gate_required - set(gates))}")
    if gates["chronological_blocks"] != 6:
        raise ValueError("chronological_blocks_must_be_six")
    if type(gates["min_decision_boundaries"]) is not int or gates["min_decision_boundaries"] <= 0:
        raise ValueError("invalid_min_decision_boundaries")
    if type(gates["min_forward_span_hours"]) is not int or gates["min_forward_span_hours"] <= 0:
        raise ValueError("invalid_min_forward_span_hours")
    if type(gates["max_negative_blocks"]) is not int or gates["max_negative_blocks"] < 0:
        raise ValueError("invalid_max_negative_blocks")
    if type(gates["bootstrap_resamples"]) is not int or gates["bootstrap_resamples"] <= 0:
        raise ValueError("invalid_bootstrap_resamples")
    confidence = gates["bootstrap_confidence"]
    # ADR-007 locks the gate to a 95% clustered-bootstrap CI; clustered_bootstrap()
    # hardcodes the 2.5th/97.5th percentiles and does not take a confidence
    # parameter. Rather than silently ignoring a different configured value here,
    # reject anything but the one value the implementation actually computes.
    if not isinstance(confidence, (int, float)) or confidence != 0.95:
        raise ValueError("bootstrap_confidence_must_be_0_95")

    candidates = data["candidates"]
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("candidates_must_be_nonempty_list")
    seen_ids: set[str] = set()
    resolved: list[dict[str, Any]] = []
    for entry in candidates:
        cand_required = {"experiment_id", "minimum_risk_bps", "cost_stress_total_bps", "activation_cutoff_ms"}
        if not cand_required.issubset(entry):
            raise ValueError(f"missing_candidate_keys:{sorted(cand_required - set(entry))}")
        experiment_id = entry["experiment_id"]
        if not isinstance(experiment_id, str) or not experiment_id:
            raise ValueError("invalid_experiment_id")
        if experiment_id in seen_ids:
            raise ValueError(f"duplicate_experiment_id:{experiment_id}")
        seen_ids.add(experiment_id)
        for key in ("minimum_risk_bps", "cost_stress_total_bps"):
            value = entry[key]
            if not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"invalid_{key}:{experiment_id}")
        if type(entry["activation_cutoff_ms"]) is not int or entry["activation_cutoff_ms"] <= 0:
            raise ValueError(f"invalid_activation_cutoff_ms:{experiment_id}")
        base = {
            "experiment_id": experiment_id,
            "minimum_risk_bps": float(entry["minimum_risk_bps"]),
            "cost_stress_total_bps": float(entry["cost_stress_total_bps"]),
            "activation_cutoff_ms": entry["activation_cutoff_ms"],
        }
        resolved.append({**base, "config_sha256": _cohort._canonical_hash(base)})
    result = dict(data)
    result["candidates"] = resolved
    return result


def _check_frozen(prior_path: Path, candidate: Mapping[str, Any]) -> None:
    """Refuse to overwrite a candidate whose params/cutoff changed in place.

    A candidate's config_sha256 (which covers minimum_risk_bps,
    cost_stress_total_bps and activation_cutoff_ms) must never change once a
    candidate with that experiment_id has produced its first output. A
    changed threshold requires a new experiment_id (ADR-007 governance rule).
    """
    if not prior_path.exists():
        return
    try:
        prior = json.loads(prior_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    prior_hash = prior.get("config_sha256")
    if prior_hash is not None and prior_hash != candidate["config_sha256"]:
        raise ValueError(
            f"candidate_config_changed_in_place:{candidate['experiment_id']} "
            f"prior_config_sha256={prior_hash} new_config_sha256={candidate['config_sha256']}; "
            "a changed threshold or activation cutoff requires a new experiment_id"
        )


def _rows(hypotheses: Iterable[Mapping[str, Any]], outcomes: Mapping[str, Mapping[str, Any]],
          candidate: Mapping[str, Any]) -> list[dict[str, Any]]:
    cfg = {"activation_cutoff_ms": candidate["activation_cutoff_ms"],
           "minimum_risk_bps": candidate["minimum_risk_bps"]}
    rows: list[dict[str, Any]] = []
    for hypothesis in hypotheses:
        if hypothesis.get("cohort") != "ELIGIBLE":
            continue
        opening = hypothesis.get("opening_observation") or {}
        decision_time = opening.get("decision_time")
        if type(decision_time) is not int:
            continue
        assignment = _cohort.classify(hypothesis, cfg)
        direction = hypothesis.get("direction") if hypothesis.get("direction") in {"long", "short"} else "unknown"
        outcome = outcomes.get(str(hypothesis.get("hypothesis_id")))
        state = (outcome or {}).get("state")
        gross = _cohort._number((outcome or {}).get("realized_r_gross")) if outcome else None
        decided = state in _cohort.DECIDED and gross is not None
        risk_bps = assignment["risk_bps"]
        # cost_ready must gate on this candidate's own minimum_risk_bps (assignment
        # ["cost_viable"], computed by classify() from THIS candidate's cfg), not
        # merely risk_bps > 0. Otherwise a candidate that raises the risk floor
        # (e.g. v2_c1_risk_floor_50) would not actually exclude rows below its own
        # floor and would become economically identical to the baseline for gate
        # purposes. risk_bps > 0 is kept as a defensive guard against division by
        # zero in net_r below.
        cost_ready = bool(decided and assignment["cost_viable"] and risk_bps is not None and risk_bps > 0)
        net_r = (gross - candidate["cost_stress_total_bps"] / risk_bps) if cost_ready else None
        rows.append({
            "scope": assignment["scope"],
            "role": assignment["late_entry_risk"],
            "direction": direction,
            "decision_time": decision_time,
            "state": state,
            "gross": gross,
            "decided": decided,
            "cost_ready": cost_ready,
            "net_r": net_r,
        })
    return rows


def _bucket(rows_for_key: list[dict[str, Any]]) -> dict[str, Any]:
    decided_rows = [row for row in rows_for_key if row["decided"]]
    n = len(decided_rows)
    target_first = sum(1 for row in decided_rows if row["state"] == _cohort.TARGET)
    stop_first = sum(1 for row in decided_rows if row["state"] == _cohort.STOP)
    gross_values = [row["gross"] for row in decided_rows]
    boundaries_all = {row["decision_time"] for row in rows_for_key}
    return {
        "hypotheses": len(rows_for_key),
        "decided": n,
        "target_first": target_first,
        "stop_first": stop_first,
        "target_first_rate": target_first / n if n else None,
        "target_first_rate_wilson95": wilson(target_first, n) if n else None,
        "gross_expectancy_r": statistics.fmean(gross_values) if gross_values else None,
        "decision_boundaries": len(boundaries_all),
    }


def _gates(rows_for_key: list[dict[str, Any]], candidate: Mapping[str, Any],
           gates_cfg: Mapping[str, Any], role: str, direction: str) -> dict[str, Any]:
    cost_ready_rows = [row for row in rows_for_key if row["cost_ready"]]
    pairs = [(row["decision_time"], row["net_r"]) for row in cost_ready_rows]
    boundaries = sorted({t for t, _ in pairs})
    span_hours = ((boundaries[-1] - boundaries[0]) / 3_600_000.0) if len(boundaries) >= 2 else 0.0
    blocks = time_blocks_six(pairs)
    blocks_complete = all(block["n"] > 0 for block in blocks)
    negative_blocks = sum(1 for block in blocks if block["mean_r"] is not None and block["mean_r"] < 0)
    ci = clustered_bootstrap(
        pairs, resamples=gates_cfg["bootstrap_resamples"],
        seed_parts=(candidate["experiment_id"], candidate["config_sha256"], role, direction),
    )

    reasons: list[str] = []
    boundaries_ok = len(boundaries) >= gates_cfg["min_decision_boundaries"]
    if not boundaries_ok:
        reasons.append("insufficient_decision_boundaries")
    span_ok = span_hours >= gates_cfg["min_forward_span_hours"]
    if not span_ok:
        reasons.append("insufficient_forward_span")
    if not blocks_complete:
        reasons.append("incomplete_chronological_blocks")
        blocks_ok = False
    else:
        blocks_ok = negative_blocks <= gates_cfg["max_negative_blocks"]
        if not blocks_ok:
            reasons.append("too_many_negative_blocks")
    ci_ok = ci is not None and ci[0] > 0
    if ci is None:
        reasons.append("bootstrap_undefined")
    elif not ci_ok:
        reasons.append("bootstrap_ci_not_above_zero")

    return {
        "eligibility": "CANDIDATE_ELIGIBLE",
        "cost_ready_decision_boundaries": len(boundaries),
        "forward_span_hours": span_hours,
        "chronological_blocks": blocks,
        "negative_blocks": negative_blocks,
        "cost_stress_expectancy_r": statistics.fmean([value for _, value in pairs]) if pairs else None,
        "cost_stress_cluster_bootstrap95": ci,
        "passes_gates": boundaries_ok and span_ok and blocks_ok and ci_ok,
        "reasons": reasons,
    }


def _diagnostic_gates(rows_for_key: list[dict[str, Any]]) -> dict[str, Any]:
    cost_ready_rows = [row for row in rows_for_key if row["cost_ready"]]
    pairs = [(row["decision_time"], row["net_r"]) for row in cost_ready_rows]
    return {
        "eligibility": "DIAGNOSTIC_ONLY",
        "cost_ready_decision_boundaries": len({t for t, _ in pairs}),
        "cost_stress_expectancy_r": statistics.fmean([value for _, value in pairs]) if pairs else None,
        "passes_gates": False,
        "reasons": ["pooled_or_control_never_eligible"],
    }


def _evaluate_candidate(candidate: Mapping[str, Any], hypotheses: Iterable[Mapping[str, Any]],
                         outcomes: Mapping[str, Mapping[str, Any]], gates_cfg: Mapping[str, Any],
                         now_ms: int) -> dict[str, Any]:
    rows = _rows(hypotheses, outcomes, candidate)
    cohorts: dict[str, Any] = {}
    for scope in ("FORWARD_FROZEN", "HISTORICAL_DIAGNOSTIC"):
        scope_rows = [row for row in rows if row["scope"] == scope]
        roles_out: dict[str, Any] = {}
        for role in ALL_ROLES:
            role_rows = [row for row in scope_rows if row["role"] == role]
            if not role_rows:
                continue
            directions_out: dict[str, Any] = {}
            for direction in ALL_DIRECTIONS:
                direction_rows = role_rows if direction == "all" else [
                    row for row in role_rows if row["direction"] == direction
                ]
                if not direction_rows:
                    continue
                bucket = _bucket(direction_rows)
                eligible_for_gates = (
                    scope == "FORWARD_FROZEN" and role in ROLES_WITH_GATES and direction in DIRECTIONS_WITH_GATES
                )
                bucket["gates"] = (
                    _gates(direction_rows, candidate, gates_cfg, role, direction)
                    if eligible_for_gates else _diagnostic_gates(direction_rows)
                )
                directions_out[direction] = bucket
            if directions_out:
                roles_out[role] = directions_out
        cohorts[scope] = roles_out
    return {
        "schema_version": SCHEMA,
        **AUTHORITY,
        "experiment_id": candidate["experiment_id"],
        "config_sha256": candidate["config_sha256"],
        "activation_cutoff_ms": candidate["activation_cutoff_ms"],
        "params": {
            "minimum_risk_bps": candidate["minimum_risk_bps"],
            "cost_stress_total_bps": candidate["cost_stress_total_bps"],
        },
        "selection_gates": dict(gates_cfg),
        "updated_at_ms": now_ms,
        "health_state": "HEALTHY",
        "cohorts": cohorts,
    }


def run(root: Path, *, now_ms: int, config_path: Path | None = None,
        output_dir: Path | None = None) -> dict[str, Any]:
    root = Path(root)
    manifest = load_manifest(Path(config_path) if config_path else root / CONFIG_RELATIVE)
    destination = Path(output_dir) if output_dir else root / OUTPUT_DIR_RELATIVE
    index_path = destination / INDEX_NAME

    if not manifest["enabled"]:
        index = {
            "schema_version": INDEX_SCHEMA, **AUTHORITY,
            "health_state": "DISABLED", "updated_at_ms": now_ms, "candidates": [],
        }
        _cohort._atomic_write(index_path, index)
        return index

    hypotheses = _cohort._read_unique(root / _cohort.HYPOTHESES_RELATIVE, "hypothesis_id")
    outcomes = _cohort._read_unique(root / _cohort.OUTCOMES_RELATIVE, "hypothesis_id")
    gates_cfg = manifest["selection_gates"]

    index_entries: list[dict[str, Any]] = []
    for candidate in manifest["candidates"]:
        candidate_path = destination / f"{candidate['experiment_id']}_latest.json"
        _check_frozen(candidate_path, candidate)
        payload = _evaluate_candidate(candidate, hypotheses.values(), outcomes, gates_cfg, now_ms)
        _cohort._atomic_write(candidate_path, payload)
        try:
            output_ref = str(candidate_path.relative_to(root))
        except ValueError:
            output_ref = str(candidate_path)
        index_entries.append({
            "experiment_id": candidate["experiment_id"],
            "config_sha256": candidate["config_sha256"],
            "activation_cutoff_ms": candidate["activation_cutoff_ms"],
            "health_state": payload["health_state"],
            "output_path": output_ref,
        })

    index = {
        "schema_version": INDEX_SCHEMA, **AUTHORITY,
        "health_state": "HEALTHY", "updated_at_ms": now_ms, "candidates": index_entries,
    }
    _cohort._atomic_write(index_path, index)
    return index

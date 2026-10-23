import hashlib
import json
import socket
from pathlib import Path

import pytest

from research_lab.alpha_program_v1 import cpc_explosion_v2_cohort as v2cohort
from research_lab.alpha_program_v1 import cpc_explosion_v2_experiment_matrix as matrix
from research_lab.alpha_program_v1.tests.test_cpc_explosion_v2_cohort import (
    config as cohort_config,
    hypothesis,
    outcome,
    write_ledger,
)


DEFAULT_GATES = {
    "min_decision_boundaries": 150,
    "min_forward_span_hours": 720,
    "chronological_blocks": 6,
    "max_negative_blocks": 1,
    "bootstrap_resamples": 2000,
    "bootstrap_confidence": 0.95,
}


def manifest(tmp_path: Path, candidates: list[dict], gates: dict | None = None,
             enabled: bool = True, name: str = "experiments.json") -> Path:
    payload = {
        "schema_version": "CPCExplosionV2ExperimentsConfigV1",
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "enabled": enabled,
        "selection_gates": gates or DEFAULT_GATES,
        "candidates": candidates,
    }
    path = tmp_path / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def candidate(experiment_id: str, *, minimum_risk_bps: float = 40.0,
              cost_stress_total_bps: float = 10.0, activation_cutoff_ms: int = 1) -> dict:
    return {
        "experiment_id": experiment_id,
        "minimum_risk_bps": minimum_risk_bps,
        "cost_stress_total_bps": cost_stress_total_bps,
        "activation_cutoff_ms": activation_cutoff_ms,
    }


def series(prefix: str, count: int, *, risk: str, target: bool, direction: str = "long",
           start_ms: int = 10_000, step_ms: int = 18_000_000, entry: float = 100.0,
           distance: float = 1.0) -> tuple[list[dict], list[dict]]:
    hyps, outs = [], []
    for i in range(count):
        hid = f"{prefix}_{i}"
        hyps.append(hypothesis(hid, decision=start_ms + i * step_ms, risk=risk,
                                entry=entry, distance=distance, direction=direction))
        outs.append(outcome(hid, target))
    return hyps, outs


# --- manifest validation -----------------------------------------------------

def test_manifest_rejects_missing_keys(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"schema_version": "CPCExplosionV2ExperimentsConfigV1"}), encoding="utf-8")
    with pytest.raises(ValueError):
        matrix.load_manifest(path)


def test_manifest_requires_exactly_six_chronological_blocks(tmp_path):
    gates = {**DEFAULT_GATES, "chronological_blocks": 4}
    path = manifest(tmp_path, [candidate("v2_c0_baseline")], gates=gates)
    with pytest.raises(ValueError):
        matrix.load_manifest(path)


def test_manifest_rejects_bootstrap_confidence_other_than_0_95(tmp_path):
    gates = {**DEFAULT_GATES, "bootstrap_confidence": 0.90}
    path = manifest(tmp_path, [candidate("v2_c0_baseline")], gates=gates)
    with pytest.raises(ValueError, match="bootstrap_confidence_must_be_0_95"):
        matrix.load_manifest(path)


def test_manifest_rejects_duplicate_experiment_ids(tmp_path):
    path = manifest(tmp_path, [candidate("dup"), candidate("dup", minimum_risk_bps=50.0)])
    with pytest.raises(ValueError):
        matrix.load_manifest(path)


def test_manifest_computes_stable_config_hash(tmp_path):
    path = manifest(tmp_path, [candidate("v2_c0_baseline")])
    loaded_a = matrix.load_manifest(path)
    loaded_b = matrix.load_manifest(path)
    assert loaded_a["candidates"][0]["config_sha256"] == loaded_b["candidates"][0]["config_sha256"]


# --- cost_ready must respect each candidate's own minimum_risk_bps -----------

def test_cost_ready_respects_per_candidate_minimum_risk_bps():
    """Regression for the defect found in Codex review: cost_ready must gate on
    assignment['cost_viable'] (this candidate's own minimum_risk_bps), not just
    risk_bps > 0. A 45 bps row is cost-ready under a 40 bps floor (v2_c0) but
    must NOT be cost-ready under a 50 bps floor (v2_c1); otherwise raising the
    floor would not actually exclude anything and c1 would be economically
    identical to c0 for gate metrics.
    """
    row = hypothesis("r45", decision=1_000, risk="EXTENDED", entry=100.0, distance=0.45)
    outcomes_map = {"r45": outcome("r45", True)}
    c0 = candidate("v2_c0_baseline", minimum_risk_bps=40.0, cost_stress_total_bps=10.0)
    c1 = candidate("v2_c1_risk_floor_50", minimum_risk_bps=50.0, cost_stress_total_bps=10.0)

    rows_c0 = matrix._rows([row], outcomes_map, c0)
    rows_c1 = matrix._rows([row], outcomes_map, c1)

    assert rows_c0[0]["cost_ready"] is True
    assert rows_c0[0]["net_r"] is not None
    assert rows_c1[0]["cost_ready"] is False
    assert rows_c1[0]["net_r"] is None


# --- run(): disabled, network, isolation -------------------------------------

def test_run_disabled_writes_disabled_index_only(tmp_path):
    path = manifest(tmp_path, [candidate("v2_c0_baseline")], enabled=False)
    output_dir = tmp_path / "out"
    result = matrix.run(tmp_path, now_ms=1_000, config_path=path, output_dir=output_dir)
    assert result["health_state"] == "DISABLED"
    assert result["candidates"] == []
    assert not any(output_dir.glob("v2_c0_baseline_latest.json"))


def test_run_has_no_network_and_isolated_candidate_files(tmp_path, monkeypatch):
    hyps, outs = series("a", 6, risk="EXTENDED", target=True)
    write_ledger(tmp_path, v2cohort.HYPOTHESES_RELATIVE, hyps)
    write_ledger(tmp_path, v2cohort.OUTCOMES_RELATIVE, outs)
    path = manifest(tmp_path, [
        candidate("v2_c0_baseline", minimum_risk_bps=40.0, cost_stress_total_bps=10.0),
        candidate("v2_c1_risk_floor_50", minimum_risk_bps=50.0, cost_stress_total_bps=10.0),
    ], gates={**DEFAULT_GATES, "min_decision_boundaries": 3, "min_forward_span_hours": 1,
              "bootstrap_resamples": 200})

    def forbidden(*_args, **_kwargs):
        raise AssertionError("network access is forbidden")

    monkeypatch.setattr(socket, "socket", forbidden)
    output_dir = tmp_path / "out"
    index = matrix.run(tmp_path, now_ms=2_000, config_path=path, output_dir=output_dir)

    assert index["additional_exchange_requests"] == 0
    assert index["network_access"] == "NONE"
    assert {entry["experiment_id"] for entry in index["candidates"]} == {
        "v2_c0_baseline", "v2_c1_risk_floor_50",
    }
    file_a = json.loads((output_dir / "v2_c0_baseline_latest.json").read_text())
    file_b = json.loads((output_dir / "v2_c1_risk_floor_50_latest.json").read_text())
    assert file_a["experiment_id"] == "v2_c0_baseline"
    assert file_b["experiment_id"] == "v2_c1_risk_floor_50"
    assert file_a["config_sha256"] != file_b["config_sha256"]
    assert file_a["additional_exchange_requests"] == 0
    assert file_b["new_bbo_requests"] == 0
    assert file_b["new_kline_requests"] == 0


# --- governance: frozen candidates -------------------------------------------

def test_frozen_candidate_rejects_in_place_change(tmp_path):
    hyps, outs = series("a", 6, risk="EXTENDED", target=True)
    write_ledger(tmp_path, v2cohort.HYPOTHESES_RELATIVE, hyps)
    write_ledger(tmp_path, v2cohort.OUTCOMES_RELATIVE, outs)
    gates = {**DEFAULT_GATES, "min_decision_boundaries": 3, "min_forward_span_hours": 1,
             "bootstrap_resamples": 100}
    output_dir = tmp_path / "out"

    first = manifest(tmp_path, [candidate("v2_x", minimum_risk_bps=40.0)], gates=gates, name="m1.json")
    matrix.run(tmp_path, now_ms=1_000, config_path=first, output_dir=output_dir)

    changed = manifest(tmp_path, [candidate("v2_x", minimum_risk_bps=45.0)], gates=gates, name="m2.json")
    with pytest.raises(ValueError, match="candidate_config_changed_in_place"):
        matrix.run(tmp_path, now_ms=2_000, config_path=changed, output_dir=output_dir)

    # Re-running with the identical config is idempotent, not a violation.
    same = manifest(tmp_path, [candidate("v2_x", minimum_risk_bps=40.0)], gates=gates, name="m3.json")
    matrix.run(tmp_path, now_ms=3_000, config_path=same, output_dir=output_dir)


# --- MATURE and pooled "all" are always diagnostic-only ----------------------

def test_mature_and_pooled_all_are_diagnostic_only(tmp_path):
    hyps, outs = series("e", 6, risk="EXTENDED", target=True)
    mature_hyps, mature_outs = series("m", 6, risk="MATURE", target=True)
    write_ledger(tmp_path, v2cohort.HYPOTHESES_RELATIVE, hyps + mature_hyps)
    write_ledger(tmp_path, v2cohort.OUTCOMES_RELATIVE, outs + mature_outs)
    gates = {**DEFAULT_GATES, "min_decision_boundaries": 5, "min_forward_span_hours": 1,
             "bootstrap_resamples": 200}
    path = manifest(tmp_path, [candidate("v2_c0_baseline")], gates=gates)
    output_dir = tmp_path / "out"

    matrix.run(tmp_path, now_ms=1_000, config_path=path, output_dir=output_dir)
    payload = json.loads((output_dir / "v2_c0_baseline_latest.json").read_text())
    forward = payload["cohorts"]["FORWARD_FROZEN"]

    mature_gate = forward["MATURE"]["all"]["gates"]
    assert mature_gate["eligibility"] == "DIAGNOSTIC_ONLY"
    assert mature_gate["passes_gates"] is False

    extended_long_gate = forward["EXTENDED"]["long"]["gates"]
    assert extended_long_gate["eligibility"] == "CANDIDATE_ELIGIBLE"
    assert extended_long_gate["passes_gates"] is True

    extended_all_gate = forward["EXTENDED"]["all"]["gates"]
    assert extended_all_gate["eligibility"] == "DIAGNOSTIC_ONLY"
    assert extended_all_gate["passes_gates"] is False


# --- selection gates ----------------------------------------------------------

def test_role_direction_gate_passes_with_sufficient_evidence(tmp_path):
    hyps, outs = series("p", 160, risk="EXTENDED", target=True)
    write_ledger(tmp_path, v2cohort.HYPOTHESES_RELATIVE, hyps)
    write_ledger(tmp_path, v2cohort.OUTCOMES_RELATIVE, outs)
    path = manifest(tmp_path, [candidate("v2_c0_baseline")], gates=DEFAULT_GATES)
    output_dir = tmp_path / "out"

    matrix.run(tmp_path, now_ms=1_000, config_path=path, output_dir=output_dir)
    payload = json.loads((output_dir / "v2_c0_baseline_latest.json").read_text())
    gate = payload["cohorts"]["FORWARD_FROZEN"]["EXTENDED"]["long"]["gates"]

    assert gate["cost_ready_decision_boundaries"] >= 150
    assert gate["forward_span_hours"] >= 720
    assert len(gate["chronological_blocks"]) == 6
    assert gate["negative_blocks"] == 0
    assert gate["cost_stress_cluster_bootstrap95"][0] > 0
    assert gate["passes_gates"] is True
    assert gate["reasons"] == []


def test_role_direction_gate_fails_with_insufficient_boundaries(tmp_path):
    hyps, outs = series("q", 10, risk="EXTENDED", target=True)
    write_ledger(tmp_path, v2cohort.HYPOTHESES_RELATIVE, hyps)
    write_ledger(tmp_path, v2cohort.OUTCOMES_RELATIVE, outs)
    path = manifest(tmp_path, [candidate("v2_c0_baseline")], gates=DEFAULT_GATES)
    output_dir = tmp_path / "out"

    matrix.run(tmp_path, now_ms=1_000, config_path=path, output_dir=output_dir)
    payload = json.loads((output_dir / "v2_c0_baseline_latest.json").read_text())
    gate = payload["cohorts"]["FORWARD_FROZEN"]["EXTENDED"]["long"]["gates"]

    assert gate["passes_gates"] is False
    assert "insufficient_decision_boundaries" in gate["reasons"]


def test_one_negative_block_passes_two_negative_blocks_fail(tmp_path):
    gates = {**DEFAULT_GATES, "min_decision_boundaries": 20, "min_forward_span_hours": 1,
             "bootstrap_resamples": 200}

    def build(negative_count: int) -> tuple[list[dict], list[dict]]:
        positive_n = 24 - negative_count
        pos_h, pos_o = series("r", positive_n, risk="EXTENDED", target=True,
                               start_ms=0, step_ms=3_600_000)
        neg_h, neg_o = series("s", negative_count, risk="EXTENDED", target=False,
                               start_ms=positive_n * 3_600_000, step_ms=3_600_000)
        return pos_h + neg_h, pos_o + neg_o

    one_hyps, one_outs = build(4)
    write_ledger(tmp_path / "one", v2cohort.HYPOTHESES_RELATIVE, one_hyps)
    write_ledger(tmp_path / "one", v2cohort.OUTCOMES_RELATIVE, one_outs)
    one_path = manifest(tmp_path, [candidate("v2_one")], gates=gates, name="one.json")
    one_out = tmp_path / "one_out"
    matrix.run(tmp_path / "one", now_ms=1_000, config_path=one_path, output_dir=one_out)
    one_payload = json.loads((one_out / "v2_one_latest.json").read_text())
    one_gate = one_payload["cohorts"]["FORWARD_FROZEN"]["EXTENDED"]["long"]["gates"]
    assert one_gate["negative_blocks"] == 1
    assert one_gate["passes_gates"] is True

    two_hyps, two_outs = build(8)
    write_ledger(tmp_path / "two", v2cohort.HYPOTHESES_RELATIVE, two_hyps)
    write_ledger(tmp_path / "two", v2cohort.OUTCOMES_RELATIVE, two_outs)
    two_path = manifest(tmp_path, [candidate("v2_two")], gates=gates, name="two.json")
    two_out = tmp_path / "two_out"
    matrix.run(tmp_path / "two", now_ms=1_000, config_path=two_path, output_dir=two_out)
    two_payload = json.loads((two_out / "v2_two_latest.json").read_text())
    two_gate = two_payload["cohorts"]["FORWARD_FROZEN"]["EXTENDED"]["long"]["gates"]
    assert two_gate["negative_blocks"] == 2
    assert two_gate["passes_gates"] is False
    assert "too_many_negative_blocks" in two_gate["reasons"]


# --- V1 and the existing single-cohort evaluator stay untouched --------------

def test_cohort_module_and_output_untouched_after_matrix_run(tmp_path):
    cohort_source = Path(v2cohort.__file__)
    before_hash = hashlib.sha256(cohort_source.read_bytes()).hexdigest()

    hyps, outs = series("z", 6, risk="EXTENDED", target=True)
    write_ledger(tmp_path, v2cohort.HYPOTHESES_RELATIVE, hyps)
    write_ledger(tmp_path, v2cohort.OUTCOMES_RELATIVE, outs)

    cohort_output = tmp_path / "cohort_latest.json"
    v2cohort.run(tmp_path, now_ms=5_000, config_path=cohort_config(tmp_path, activation=1),
                 output_path=cohort_output)
    cohort_bytes_before = cohort_output.read_bytes()

    matrix_path = manifest(tmp_path, [candidate("v2_c0_baseline")], gates={
        **DEFAULT_GATES, "min_decision_boundaries": 3, "min_forward_span_hours": 1,
        "bootstrap_resamples": 100,
    })
    matrix.run(tmp_path, now_ms=6_000, config_path=matrix_path, output_dir=tmp_path / "matrix_out")

    after_hash = hashlib.sha256(cohort_source.read_bytes()).hexdigest()
    assert before_hash == after_hash
    assert cohort_output.read_bytes() == cohort_bytes_before

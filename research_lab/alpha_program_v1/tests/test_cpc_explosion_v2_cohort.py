import json
import socket
from pathlib import Path

from research_lab.alpha_program_v1 import cpc_explosion_v2_cohort as v2


def config(tmp_path: Path, activation: int = 2_000) -> Path:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({
        "schema_version": "CPCExplosionV2CohortConfigV1",
        "status": "EXPERIMENTAL_OBSERVATION_ONLY",
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "enabled": True,
        "activation_cutoff_ms": activation,
        "source_geometry": "ATR1_STOP_2R_TARGET_4H_V1",
        "cost_stress_total_bps": 10.0,
        "minimum_risk_bps": 40.0,
        "summary_window_days": 7,
    }), encoding="utf-8")
    return path


def hypothesis(hid: str, *, decision: int, risk: str, entry: float = 100.0,
               distance: float = 0.5, direction: str = "long") -> dict:
    return {
        "hypothesis_id": hid,
        "cohort": "ELIGIBLE",
        "direction": direction,
        "entry": {"price": entry},
        "risk": {"r_distance": distance},
        "opening_observation": {"decision_time": decision, "late_entry_risk": risk},
    }


def outcome(hid: str, target: bool) -> dict:
    return {
        "hypothesis_id": hid,
        "state": v2.TARGET if target else v2.STOP,
        "realized_r_gross": 2.0 if target else -1.0,
    }


def write_ledger(root: Path, relative: Path, rows: list[dict]) -> None:
    directory = root / relative
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "date=2026-09-28.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )


def test_roles_scope_and_cost_are_separate(tmp_path):
    cfg = v2.load_config(config(tmp_path))
    fresh = v2.classify(hypothesis("f", decision=2_100, risk="FRESH"), cfg)
    extended = v2.classify(hypothesis("e", decision=2_100, risk="EXTENDED"), cfg)
    mature = v2.classify(hypothesis("m", decision=1_900, risk="MATURE"), cfg)
    assert fresh["role"] == "FRESH_DETECTION_COST_VIABLE"
    assert extended["role"] == "EXTENDED_CONFIRMATION_COST_VIABLE"
    assert mature["role"] == "MATURE_NEGATIVE_CONTROL"
    assert mature["scope"] == "HISTORICAL_DIAGNOSTIC"
    assert not any(item["included_in_entry_plan_verdict"] for item in (fresh, extended, mature))


def test_run_has_no_network_and_preserves_forward_boundary(tmp_path, monkeypatch):
    rows = [
        hypothesis("old", decision=1_900, risk="FRESH"),
        hypothesis("new", decision=2_100, risk="EXTENDED", direction="short"),
    ]
    write_ledger(tmp_path, v2.HYPOTHESES_RELATIVE, rows)
    write_ledger(tmp_path, v2.OUTCOMES_RELATIVE, [outcome("old", True), outcome("new", False)])

    def forbidden(*_args, **_kwargs):
        raise AssertionError("network access is forbidden")

    monkeypatch.setattr(socket, "socket", forbidden)
    output = tmp_path / "latest.json"
    result = v2.run(
        tmp_path, now_ms=3_000, config_path=config(tmp_path), output_path=output
    )
    assert result["additional_exchange_requests"] == 0
    assert result["source_contract"]["new_bbo_requests"] == 0
    assert result["source_contract"]["new_kline_requests"] == 0
    assert "HISTORICAL_DIAGNOSTIC" in result["cohorts"]
    assert "FORWARD_FROZEN" in result["cohorts"]
    assert json.loads(output.read_text())["health_state"] == "HEALTHY"


def test_mature_never_enters_plan_verdict(tmp_path):
    cfg = v2.load_config(config(tmp_path))
    assignment = v2.classify(hypothesis("m", decision=2_100, risk="MATURE"), cfg)
    assert assignment["semantics"] == "NEGATIVE_CONTROL_ONLY"
    assert assignment["included_in_entry_plan_verdict"] is False

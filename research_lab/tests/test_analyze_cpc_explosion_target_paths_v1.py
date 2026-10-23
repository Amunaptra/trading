import pytest

from research_lab.scripts.analyze_cpc_explosion_target_paths_v1 import (
    STOP,
    TARGET,
    chronological_split,
    metrics,
    rules,
)


def row(*, time_ms: int, state: str, risk_bps: float = 50.0, **overrides):
    value = {
        "decision_time": time_ms,
        "outcome_state": state,
        "gross_r": 2.0 if state == TARGET else -1.0,
        "risk_bps": risk_bps,
        "late_entry_risk": "FRESH",
        "bars_beyond_level": 0,
        "extension_atr": 1.5,
        "score": 0.74,
        "price_score": 0.7,
        "volume_score": 0.9,
    }
    value.update(overrides)
    return value


def test_metrics_applies_cost_in_r_units():
    result = metrics(
        [row(time_ms=1, state=TARGET), row(time_ms=2, state=STOP)],
        cost_bps=10.0,
    )
    assert result["target_rate"] == 0.5
    assert result["gross_expectancy_r"] == 0.5
    assert result["cost_stress_expectancy_r"] == pytest.approx(0.3)
    assert result["decision_boundaries"] == 2


def test_split_never_divides_a_decision_boundary():
    rows = [
        row(time_ms=1, state=TARGET),
        row(time_ms=1, state=STOP),
        row(time_ms=2, state=STOP),
        row(time_ms=3, state=TARGET),
        row(time_ms=4, state=STOP),
    ]
    development, validation, boundary = chronological_split(rows, 0.5)
    assert boundary == 3
    assert {item["decision_time"] for item in development} == {1, 2}
    assert {item["decision_time"] for item in validation} == {3, 4}


def test_balanced_v2_is_explicit_and_cost_aware():
    predicate = next(rule.predicate for rule in rules() if rule.name == "balanced_v2_hypothesis")
    assert predicate(row(time_ms=1, state=TARGET))
    assert not predicate(row(time_ms=1, state=TARGET, risk_bps=39.9))
    assert not predicate(row(time_ms=1, state=TARGET, late_entry_risk="MATURE"))
    assert not predicate(row(time_ms=1, state=TARGET, price_score=0.95))


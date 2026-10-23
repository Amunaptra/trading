import json

from research_lab.validation_harness.simple_indicator_benchmark_lab.run_validation_b5 import (
    _eligible_context,
    _evidence_grade,
)
from research_lab.validation_harness.simple_indicator_benchmark_lab.spec_b5 import build_spec


def test_spec_hash_is_reproducible() -> None:
    assert build_spec() == build_spec()
    assert len(build_spec()["spec_payload_sha256"]) == 64


def test_frozen_or_rule() -> None:
    assert _eligible_context({"contexts": {"pre_trend_score": "[0,0.75)", "decision_momentum_decay": "[1.5,2)"}})
    assert _eligible_context({"contexts": {"pre_trend_score": "[-0.75,0)", "decision_momentum_decay": "[2,inf)"}})
    assert not _eligible_context({"contexts": {"pre_trend_score": "[-0.75,0)", "decision_momentum_decay": "[1.5,2)"}})


def test_low_sample_is_not_failure_label() -> None:
    assert _evidence_grade(20, 4) == "LOW"
    assert _evidence_grade(80, 6) == "MODERATE"

from research_lab.validation_harness.simple_indicator_benchmark_lab.run_long_rsr_conditional_candidates_v1 import (
    _acute_momentum_extension,
    _mild_positive_pretrend,
)


def test_rules_are_explicit() -> None:
    context = {
        "pre_trend_score": "[0,0.75)",
        "decision_momentum_decay": "[2,inf)",
    }
    assert _mild_positive_pretrend(context)
    assert _acute_momentum_extension(context)

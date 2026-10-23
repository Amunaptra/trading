from research_lab.validation_harness.simple_indicator_benchmark_lab.run_long_rsr_context_atlas_v1 import (
    _fold,
    _label,
)


def test_label_boundaries_are_left_closed() -> None:
    edges = (0.0, 1.0)
    assert _label(-1.0, edges) == "[-inf,0)"
    assert _label(0.0, edges) == "[0,1)"
    assert _label(1.0, edges) == "[1,inf)"


def test_fold_is_bounded() -> None:
    assert _fold(0) == 1
    assert _fold(9_999_999_999_999) == 3

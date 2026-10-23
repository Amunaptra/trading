from research_lab.scripts.diagnose_breakout_continuation_entries_v1 import (
    candidate_verdict,
    fixed_bin,
)


def split(n: int, gross: float, net: float) -> dict:
    return {
        "n": n,
        "gross_expectancy_usdt": gross,
        "net_expectancy_usdt": net,
    }


def test_candidate_requires_validation_and_audit_positive() -> None:
    result = {
        "train": split(100, 1.0, 0.8),
        "validation": split(40, 0.2, 0.1),
        "audit": split(40, -0.1, -0.2),
    }
    assert candidate_verdict(result) == "FAIL_NO_STABLE_POSITIVE_EDGE"


def test_candidate_requires_capacity() -> None:
    result = {
        "train": split(100, 1.0, 0.8),
        "validation": split(29, 0.2, 0.1),
        "audit": split(40, 0.3, 0.2),
    }
    assert candidate_verdict(result) == "INSUFFICIENT_CAPACITY"


def test_candidate_pass_is_only_exploratory() -> None:
    result = {
        "train": split(100, -0.1, -0.2),
        "validation": split(40, 0.2, 0.1),
        "audit": split(40, 0.3, 0.2),
    }
    assert candidate_verdict(result) == "EXPLORATORY_STABLE_POSITIVE_CANDIDATE"


def test_fixed_bins_are_left_closed() -> None:
    assert fixed_bin(0.5, [0.0, 0.5, 1.0], ["low", "high"]) == "high"


if __name__ == "__main__":
    test_candidate_requires_validation_and_audit_positive()
    test_candidate_requires_capacity()
    test_candidate_pass_is_only_exploratory()
    test_fixed_bins_are_left_closed()
    print("continuation_entry_diagnosis_tests=4_pass")

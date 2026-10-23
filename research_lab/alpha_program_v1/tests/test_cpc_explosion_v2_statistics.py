from research_lab.alpha_program_v1 import cpc_explosion_v2_statistics as stats


def test_wilson_handles_empty_and_returns_bounded_interval():
    assert stats.wilson(0, 0) is None
    interval = stats.wilson(5, 10)
    assert interval is not None
    low, high = interval
    assert 0.0 <= low < 0.5 < high <= 1.0


def test_deterministic_seed_is_stable_and_distinct():
    seed_a = stats.deterministic_seed("v2_c0_baseline", "hash1", "EXTENDED", "long")
    seed_a_again = stats.deterministic_seed("v2_c0_baseline", "hash1", "EXTENDED", "long")
    seed_b = stats.deterministic_seed("v2_c0_baseline", "hash1", "EXTENDED", "short")
    seed_c = stats.deterministic_seed("v2_c1_risk_floor_50", "hash2", "EXTENDED", "long")
    assert seed_a == seed_a_again
    assert seed_a != seed_b
    assert seed_a != seed_c


def _rows(count: int, value: float, start_ms: int = 0, step_ms: int = 3_600_000) -> list[tuple[int, float]]:
    return [(start_ms + i * step_ms, value) for i in range(count)]


def test_clustered_bootstrap_requires_at_least_two_boundaries():
    assert stats.clustered_bootstrap([(1, 1.0)], resamples=100, seed_parts=("a",)) is None
    assert stats.clustered_bootstrap([], resamples=100, seed_parts=("a",)) is None


def test_clustered_bootstrap_is_deterministic_per_seed_and_differs_across_seeds():
    # Continuous, distinct per-boundary values so two different RNG streams are
    # astronomically unlikely to land on identical 2.5th/97.5th percentiles by
    # coincidence (a two-value {1.0, -1.0} fixture is too coarse for that check).
    rows = [(i * 3_600_000, 1.0 + 0.013 * i) for i in range(30)]
    first = stats.clustered_bootstrap(rows, resamples=500, seed_parts=("c0", "hashA", "EXTENDED", "long"))
    second = stats.clustered_bootstrap(rows, resamples=500, seed_parts=("c0", "hashA", "EXTENDED", "long"))
    third = stats.clustered_bootstrap(rows, resamples=500, seed_parts=("c0", "hashA", "EXTENDED", "short"))
    assert first == second
    assert first != third


def test_clustered_bootstrap_all_positive_rows_gives_positive_lower_bound():
    rows = _rows(30, 2.0)
    interval = stats.clustered_bootstrap(rows, resamples=500, seed_parts=("c0", "hash", "FRESH", "long"))
    assert interval is not None
    assert interval[0] > 0


def test_time_blocks_six_always_returns_exactly_six_blocks():
    rows = _rows(12, 1.0)
    blocks = stats.time_blocks_six(rows)
    assert len(blocks) == 6
    assert sum(block["n"] for block in blocks) == 12
    assert sum(block["boundaries"] for block in blocks) == 12


def test_time_blocks_six_flags_incomplete_coverage_with_few_boundaries():
    rows = _rows(3, 1.0)
    blocks = stats.time_blocks_six(rows)
    assert len(blocks) == 6
    empty = [block for block in blocks if block["n"] == 0]
    assert empty
    for block in empty:
        assert block["mean_r"] is None


def test_time_blocks_six_detects_a_negative_block():
    positive = _rows(25, 1.0, start_ms=0)
    negative = _rows(25, -1.0, start_ms=25 * 3_600_000)
    blocks = stats.time_blocks_six(positive + negative)
    assert len(blocks) == 6
    negative_blocks = [block for block in blocks if block["mean_r"] is not None and block["mean_r"] < 0]
    assert len(negative_blocks) >= 1

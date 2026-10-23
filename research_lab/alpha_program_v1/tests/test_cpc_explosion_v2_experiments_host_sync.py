"""Contract tests for the local, undeployed host-sync artifact.

This script has no live SSH target in this environment, so these tests
statically verify the invariants ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007
requires: an exact, fixed filename list (no glob) on both the push side and
the remote install side, atomic per-file installs, and no path shared with
V1 or the single-cohort V2 evaluator.
"""
from pathlib import Path

SCRIPT_PATH = (
    Path(__file__).resolve().parents[1] / "cpc_explosion_v2_experiments_host_sync.sh"
)

FIXED_NAMES = (
    "index_latest.json",
    "v2_c0_baseline_latest.json",
    "v2_c1_risk_floor_50_latest.json",
    "v2_c2_cost_stress_15_latest.json",
)


def _source() -> str:
    return SCRIPT_PATH.read_text(encoding="utf-8")


def test_script_exists_and_is_wired_only_into_its_own_dedicated_sync_service():
    assert SCRIPT_PATH.is_file()
    timer_dir = SCRIPT_PATH.parent
    referencing = [
        unit.name for unit in timer_dir.glob("*.service")
        if SCRIPT_PATH.name in unit.read_text(encoding="utf-8")
    ]
    # Exactly the dedicated, network-enabled sync unit references this script --
    # never the AF_UNIX-restricted evaluator or any V1 service. None of these
    # units are installed/enabled by this repo; they are local, undeployed
    # artifacts checked in for Codex to review and deploy.
    assert referencing == ["cpc-explosion-v2-experiments-host-sync.service"]


def test_pushes_exactly_the_four_fixed_names_no_more_no_fewer():
    source = _source()
    for name in FIXED_NAMES:
        assert name in source
    # The NAMES array block itself should contain exactly these four lines.
    start = source.index("NAMES=(")
    end = source.index(")", start)
    block = source[start:end]
    listed = [line.strip() for line in block.splitlines()[1:] if line.strip()]
    assert listed == list(FIXED_NAMES)


def test_remote_install_iterates_explicit_arguments_not_a_glob():
    source = _source()
    after_open = source.split("<<'REMOTE'", 1)[1]
    remote_block = after_open.split("\nREMOTE\n", 1)[0]
    assert 'for name in "$@"' in remote_block
    # A staging/* (or similarly globbed) install loop must not appear.
    assert "staging\"/*" not in remote_block
    assert "*.json" not in remote_block


def test_atomic_install_pattern_present():
    source = _source()
    assert "sudo install -m 0644" in source
    assert "sudo mv -f" in source
    assert ".incoming.$$" in source


def test_fails_closed_on_missing_or_oversized_read_model():
    source = _source()
    assert "MAX_BYTES=1048576" in source
    assert '[[ -f "$SOURCE_DIR/$name" ]] || {' in source
    assert "missing required experiment read model" in source
    assert "(( size <= MAX_BYTES )) || {" in source
    assert "experiment read model exceeds" in source
    assert '[ "$size" -le "$max_bytes" ] || {' in source


def test_remote_staging_is_cleaned_on_failure():
    source = _source()
    assert "cleanup_remote_staging()" in source
    assert "trap cleanup_remote_staging RETURN" in source
    assert 'rm -rf \'$staging\'' in source


def test_never_touches_v1_or_single_cohort_evaluator_paths():
    # Exclude comment lines: the header explicitly documents, in prose, that this
    # script does NOT touch the single-cohort evaluator's file -- that mention is
    # documentation, not a functional reference, and must not trip this check.
    code_lines = (line for line in _source().splitlines() if not line.strip().startswith("#"))
    source = "\n".join(code_lines).lower()
    for forbidden in (
        "cpc_explosion_target_path_v1/hypotheses",
        "cpc_explosion_target_path_v1/outcomes",
        "cpc_explosion_v2_cohort_latest.json",
        "cpc_explosion_v2_cohort_v1.json",
    ):
        assert forbidden not in source

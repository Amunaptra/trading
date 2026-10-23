"""Contract tests for the network-enabled host-sync systemd unit/timer pair.

These are local, undeployed artifacts checked into the repo (not installed or
enabled by this change). The tests statically verify the invariants required
by ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007's operational addendum: the
evaluator stays AF_UNIX/research-only and untouched; only the new, separate
sync unit is network-enabled; the sync timer fires a few minutes after the
evaluator's; and the sync unit still only ever touches the bounded index and
the three fixed candidate files, never V1 or the single-cohort evaluator.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYNC_SERVICE = ROOT / "cpc-explosion-v2-experiments-host-sync.service"
SYNC_TIMER = ROOT / "cpc-explosion-v2-experiments-host-sync.timer"
EVALUATOR_SERVICE = ROOT / "cpc-explosion-v2-experiment-matrix.service"
EVALUATOR_TIMER = ROOT / "cpc-explosion-v2-experiment-matrix.timer"
SYNC_SCRIPT_NAME = "cpc_explosion_v2_experiments_host_sync.sh"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing: {path}"
    return path.read_text(encoding="utf-8")


def _oncalendar(text: str) -> str:
    match = re.search(r"^OnCalendar=(.+)$", text, re.MULTILINE)
    assert match, "no OnCalendar= line found"
    return match.group(1).strip()


def _five_minute_offset_seconds(oncalendar: str) -> int:
    """Parse the '*:MM/5:SS' shape used by every EXPLOSION 5-minute timer here
    into how many seconds into each 5-minute window it fires."""
    match = re.search(r"\*:(\d+)/5:(\d+)$", oncalendar)
    assert match, f"unexpected OnCalendar shape: {oncalendar}"
    minute_offset, second = int(match.group(1)), int(match.group(2))
    return minute_offset * 60 + second


def test_sync_unit_and_timer_files_exist():
    assert SYNC_SERVICE.is_file()
    assert SYNC_TIMER.is_file()


def test_sync_service_is_network_enabled_oneshot_running_the_sync_script():
    source = _read(SYNC_SERVICE)
    assert "Type=oneshot" in source
    assert "After=network-online.target" in source
    assert "Wants=network-online.target" in source
    assert SYNC_SCRIPT_NAME in source
    assert "/usr/bin/timeout" in source


def test_sync_service_does_not_restrict_to_af_unix_only():
    source = _read(SYNC_SERVICE)
    restrict_lines = [line for line in source.splitlines() if line.startswith("RestrictAddressFamilies=")]
    assert restrict_lines, "expected an explicit RestrictAddressFamilies= line"
    families = restrict_lines[0].split("=", 1)[1].split()
    assert "AF_INET" in families
    assert families != ["AF_UNIX"]


def test_sync_service_has_hardening_that_does_not_block_ssh():
    source = _read(SYNC_SERVICE)
    for directive in ("NoNewPrivileges=true", "PrivateTmp=true"):
        assert directive in source


def test_sync_timer_contract():
    source = _read(SYNC_TIMER)
    assert "Persistent=true" in source
    assert "RandomizedDelaySec=0" in source
    assert "Unit=cpc-explosion-v2-experiments-host-sync.service" in source
    assert "WantedBy=timers.target" in source


def test_sync_timer_fires_a_few_minutes_after_the_evaluator_timer():
    evaluator_offset = _five_minute_offset_seconds(_oncalendar(_read(EVALUATOR_TIMER)))
    sync_offset = _five_minute_offset_seconds(_oncalendar(_read(SYNC_TIMER)))
    assert sync_offset > evaluator_offset
    gap_seconds = sync_offset - evaluator_offset
    assert 60 <= gap_seconds <= 240, f"expected a few minutes' gap, got {gap_seconds}s"


def test_evaluator_unit_and_timer_remain_af_unix_and_research_only():
    """Regression guard: this turn must not have touched the evaluator units."""
    service = _read(EVALUATOR_SERVICE)
    assert "RestrictAddressFamilies=AF_UNIX" in service
    assert "NoNewPrivileges=true" in service
    assert "network-online" not in service
    assert "After=" not in service

    timer = _read(EVALUATOR_TIMER)
    assert "OnCalendar=*-*-* *:00/5:45" in timer


def test_sync_service_never_touches_v1_or_single_cohort_evaluator_paths():
    code_lines = (line for line in _read(SYNC_SERVICE).splitlines() if not line.strip().startswith("#"))
    source = "\n".join(code_lines).lower()
    for forbidden in (
        "cpc_explosion_target_path_v1/hypotheses",
        "cpc_explosion_target_path_v1/outcomes",
        "cpc_explosion_v2_cohort_latest.json",
        "cpc_explosion_v2_cohort_v1.json",
        "run_cpc_explosion_v2_experiment_matrix_once",
    ):
        assert forbidden not in source

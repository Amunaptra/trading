"""Behavioral (not just string-matching) tests for the host-sync script.

Runs the real script under `bash` with `ssh`/`scp` shimmed out on PATH, so we
can prove at runtime -- not just by grepping source -- that: a missing file
or an oversized file is refused with a non-zero exit and zero network calls,
and that a fully valid set makes exactly the expected ssh/scp calls. This is
skipped where bash is unavailable (e.g. a bare Windows CI shell with no WSL/
Git-Bash on PATH); the static contract tests in
test_cpc_explosion_v2_experiments_host_sync.py always run regardless.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT_PATH = (
    Path(__file__).resolve().parents[1] / "cpc_explosion_v2_experiments_host_sync.sh"
)
NAMES = (
    "index_latest.json",
    "v2_c0_baseline_latest.json",
    "v2_c1_risk_floor_50_latest.json",
    "v2_c2_cost_stress_15_latest.json",
)
MAX_BYTES = 1048576

BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="bash is not on PATH in this environment")

FAKE_SHIM = """#!/usr/bin/env bash
echo "$0 $*" >> "$LOG_FILE"
cat >/dev/null
exit 0
"""


def _make_env(tmp_path: Path, fake_bin: Path) -> dict:
    root = tmp_path / "root"
    (root / "research_lab" / "runtime" / "cpc_explosion_v2_experiments").mkdir(parents=True)
    env = dict(os.environ)
    env["PATH"] = f"{fake_bin}{os.pathsep}{env.get('PATH', '')}"
    env["CPC_EXPLOSION_ROOT"] = str(root)
    env["CPC_EXPLOSION_TRUENAS"] = "fake-user@fake-host"
    env["CPC_EXPLOSION_TRUENAS_ROOT"] = str(tmp_path / "remote_root")
    env["CPC_EXPLOSION_SYNC_KEY"] = str(tmp_path / "fake_key")
    env["LOG_FILE"] = str(tmp_path / "calls.log")
    return env


def _install_shims(fake_bin: Path) -> None:
    fake_bin.mkdir()
    for name in ("ssh", "scp"):
        path = fake_bin / name
        path.write_text(FAKE_SHIM, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)


def _source_dir(env: dict) -> Path:
    return Path(env["CPC_EXPLOSION_ROOT"]) / "research_lab" / "runtime" / "cpc_explosion_v2_experiments"


def _run(env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        [BASH, str(SCRIPT_PATH)], env=env, capture_output=True, text=True, timeout=30
    )


def _log_lines(env: dict) -> list[str]:
    log_path = Path(env["LOG_FILE"])
    if not log_path.exists():
        return []
    return [line for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_missing_file_fails_closed_with_zero_network_calls(tmp_path):
    fake_bin = tmp_path / "fake_bin"
    _install_shims(fake_bin)
    env = _make_env(tmp_path, fake_bin)
    source = _source_dir(env)
    for name in NAMES[:-1]:  # deliberately omit the last fixed file
        (source / name).write_text("{}", encoding="utf-8")

    result = _run(env)

    assert result.returncode != 0
    assert "missing required experiment read model" in result.stderr
    assert NAMES[-1] in result.stderr
    assert _log_lines(env) == []  # no ssh/scp call was ever made


def test_oversized_file_fails_closed_with_zero_network_calls(tmp_path):
    fake_bin = tmp_path / "fake_bin"
    _install_shims(fake_bin)
    env = _make_env(tmp_path, fake_bin)
    source = _source_dir(env)
    for name in NAMES:
        (source / name).write_text("{}", encoding="utf-8")
    (source / NAMES[1]).write_bytes(b"x" * (MAX_BYTES + 1))

    result = _run(env)

    assert result.returncode != 0
    assert "exceeds" in result.stderr
    assert NAMES[1] in result.stderr
    assert _log_lines(env) == []  # no ssh/scp call was ever made


def test_valid_files_produce_exactly_the_expected_network_calls(tmp_path):
    fake_bin = tmp_path / "fake_bin"
    _install_shims(fake_bin)
    env = _make_env(tmp_path, fake_bin)
    source = _source_dir(env)
    for name in NAMES:
        (source / name).write_text('{"ok": true}', encoding="utf-8")

    result = _run(env)

    assert result.returncode == 0, result.stderr
    calls = _log_lines(env)
    ssh_calls = [line for line in calls if "/ssh " in line]
    scp_calls = [line for line in calls if "/scp " in line]

    # Exactly two ssh invocations on the happy path: the initial mkdir -p, and
    # the final remote install call. No extra cleanup ssh call is issued,
    # because push_experiments resets staging_created=0 only after that
    # install call succeeds and the remote side has already removed its own
    # staging directory -- proving the RETURN-trap cleanup does not fire
    # redundantly when nothing failed.
    assert len(ssh_calls) == 2, calls
    assert "mkdir -p" in ssh_calls[0]
    for name in NAMES:
        assert name in ssh_calls[1]

    # Exactly one scp per fixed file, no more, no fewer.
    assert len(scp_calls) == len(NAMES), calls
    for name in NAMES:
        assert any(name in line for line in scp_calls)

from __future__ import annotations

import argparse
import json
import subprocess
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

try:
    from prefect import flow, task
except ImportError:  # pragma: no cover - flow must stay runnable without Prefect installed
    def flow(*_args, **_kwargs):
        def decorator(fn):
            return fn
        return decorator

    def task(*_args, **_kwargs):
        def decorator(fn):
            return fn
        return decorator


def resolve_root() -> Path:
    remote_root = Path("/srv/ai-server/trading")
    if remote_root.exists():
        return remote_root
    return Path(__file__).resolve().parents[3]


ROOT = resolve_root()
SIGNAL_ROOT = ROOT / "signal_layer"
LOCK_PATH = ROOT / "maintenance/prefect/runtime/locks/experimental_cycle_shadow.lock"
RESULT_PATH = ROOT / "maintenance/prefect/runtime/experimental_cycle_shadow_run_verification.json"
EXPECTED_OUTPUTS = [
    SIGNAL_ROOT / "runtime/experimental_plans.json",
    SIGNAL_ROOT / "runtime/experimental_summary.json",
    SIGNAL_ROOT / "runtime/experimental_relaxed_tp1_shadow_summary.json",
]
COMMAND = (
    f"{SIGNAL_ROOT}/.venv/bin/python scripts/build_experimental_plans.py --max-plans 50 && "
    f"{SIGNAL_ROOT}/.venv/bin/python scripts/enrich_experimental_research_context.py --path runtime/experimental_plans.json"
)
TIMEOUT_SECONDS = 240
LIVE_SCOPE = "system"
LIVE_SERVICE = "signal-experimental-cycle.service"
LIVE_TIMER = "signal-experimental-cycle.timer"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def file_meta(path: Path) -> dict[str, Any]:
    exists = path.exists()
    stat = path.stat() if exists else None
    age_seconds = max(0.0, time.time() - stat.st_mtime) if stat else None
    return {
        "path": str(path),
        "exists": exists,
        "size_bytes": stat.st_size if stat else None,
        "mtime": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat() if stat else None,
        "age_seconds": round(age_seconds, 2) if age_seconds is not None else None,
    }


@contextmanager
def non_blocking_lock(path: Path) -> Iterator[bool]:
    import fcntl

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            handle.seek(0)
            handle.truncate()
            handle.write(json.dumps({"pid": None, "acquired_at": now_iso(), "owner": "experimental_cycle_shadow"}))
            handle.flush()
            yield True
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def write_result(payload: dict[str, Any]) -> dict[str, Any]:
    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def systemctl_show(unit: str) -> dict[str, str]:
    proc = subprocess.run(
        ["systemctl", "show", unit, "-p", "ActiveState", "-p", "SubState", "-p", "Result", "-p", "NextElapseUSecRealtime"],
        capture_output=True,
        text=True,
        timeout=8,
        check=False,
    )
    data = {"unit": unit, "scope": LIVE_SCOPE, "returncode": str(proc.returncode)}
    for line in proc.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            data[key] = value
    if proc.returncode:
        data["error"] = (proc.stderr or proc.stdout).strip()
    return data


def live_owner_preflight() -> dict[str, Any]:
    service = systemctl_show(LIVE_SERVICE)
    timer = systemctl_show(LIVE_TIMER)
    service_active = service.get("ActiveState") == "active"
    timer_active = timer.get("ActiveState") == "active"
    return {
        "scope": LIVE_SCOPE,
        "service": service,
        "timer": timer,
        "safe_to_run": not service_active and not timer_active,
        "skip_reason": "live_service_active" if service_active else ("live_timer_active" if timer_active else None),
    }


@task(name="experimental-cycle-shadow-task")
def run_experimental_cycle(dry_run: bool = True) -> dict[str, Any]:
    if dry_run:
        return {
            "status": "dry_run",
            "owner": "systemd",
            "lock_path": str(LOCK_PATH),
            "command": COMMAND,
            "cwd": str(SIGNAL_ROOT),
            "timeout_seconds": TIMEOUT_SECONDS,
            "live_owner": {
                "scope": LIVE_SCOPE,
                "service": LIVE_SERVICE,
                "timer": LIVE_TIMER,
            },
            "expected_outputs": [str(path) for path in EXPECTED_OUTPUTS],
            "notes": [
                "Shadow wrapper only; live owner remains systemd.",
                "Real execution uses an fcntl non-blocking lock and exits if another owner is active.",
                "Real execution also skips while the live systemd timer is active.",
            ],
        }

    started = time.time()
    preflight = live_owner_preflight()
    if not preflight["safe_to_run"]:
        return write_result({
            "status": "skipped_live_owner_active",
            "reason": preflight["skip_reason"],
            "live_owner": preflight,
            "ran_at": now_iso(),
        })
    with non_blocking_lock(LOCK_PATH) as acquired:
        if not acquired:
            return write_result({
                "status": "skipped_lock_busy",
                "lock_path": str(LOCK_PATH),
                "live_owner": preflight,
                "ran_at": now_iso(),
            })
        proc = subprocess.run(
            ["/bin/bash", "-lc", COMMAND],
            cwd=str(SIGNAL_ROOT),
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    outputs = [file_meta(path) for path in EXPECTED_OUTPUTS]
    stale_outputs = [
        item["path"]
        for item in outputs
        if not item.get("exists") or item.get("age_seconds") is None or float(item["age_seconds"]) > 180
    ]
    return write_result({
        "status": "ok" if proc.returncode == 0 and not stale_outputs else "failed",
        "returncode": proc.returncode,
        "duration_seconds": round(time.time() - started, 3),
        "stdout_tail": (proc.stdout or "")[-1200:],
        "stderr_tail": (proc.stderr or "")[-1200:],
        "outputs": outputs,
        "stale_outputs": stale_outputs,
        "live_owner": preflight,
        "ran_at": now_iso(),
    })


@flow(name="experimental-cycle-shadow")
def experimental_cycle_shadow_flow(dry_run: bool = True) -> dict[str, Any]:
    return run_experimental_cycle(dry_run=dry_run)


def main() -> int:
    parser = argparse.ArgumentParser(description="Shadow wrapper for experimental_cycle")
    parser.add_argument("--dry-run", action="store_true", help="Render command and lock contract only")
    parser.add_argument("--run", action="store_true", help="Execute once with a non-blocking runtime lock")
    args = parser.parse_args()
    result = experimental_cycle_shadow_flow(dry_run=not args.run)
    print(json.dumps(result, indent=2))
    return 0 if result.get("status") in {"dry_run", "ok", "skipped_lock_busy", "skipped_live_owner_active"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
